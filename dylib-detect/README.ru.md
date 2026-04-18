# Детект инжектированных dylib / Mach-O

Три механизма:

*English: see [README.md](README.md).*

## 1. `sub_100FC43A8` — адрес → образ (image)

```c
// Для runtime-адреса `a1` обходит dyld-образы и возвращает
// (image_name, image_header), если адрес попадает в __TEXT-сегмент образа.
// Поддерживает и 32- и 64-битные Mach-O (все 4 магии:
// MH_MAGIC_64 / MH_CIGAM_64 / MH_MAGIC / MH_CIGAM).
_dyld_image_count();
for (i=0; i<n; i++) {
    hdr   = _dyld_get_image_header(i);
    slide = _dyld_get_image_vmaddr_slide(i);
    // парсит LC_SEGMENT / LC_SEGMENT_64, ищет сегмент, содержащий (a1 - slide)
    if (hit) {
        out->name   = _dyld_get_image_name(i);
        out->header = hdr;
        return 1;
    }
}
```

Используют: crash-reporter и Mach-O self-parser ниже. Сам по себе не решающий предикат — это "сантехника", через которую любое место кода может спросить "какая dylib владеет этим указателем?" (адреса функций, PC при креше, Obj-C IMP).

## 2. `sub_100FC6198` — Mach-O self/peer parser

Параметры: `(handle, base_address, path)`. Работает так:

1. Обнуляет 0xD8-байтный descriptor, кладёт Mach-O базу в offset 0.
2. `strdup` пути в offset `0x10`. *(Если path NULL — пустая строка.)*
3. Вызывает `sub_100FC4A50(base, desc+0x40, 0x1C)` — читает 0x1C байт header'а.
4. Сравнивает магию со всеми 4 значениями (`0xFEEDFACE`, `0xFEEDFACF` и их байт-свапнутые пары), выставляет внутренний "32 vs 64" флаг и указатель на handler "swap bytes" в `desc[0xD0]`.
5. Хекс-энкодит 16-байтовое поле (вероятно Mach-O UUID) в `desc+0x18` по таблице `"0123456789abcdef"` — 32-символьная lowercase-hex строка, NUL в `desc[0x38]`.
6. Читает сегмент `__TEXT`, считает дельту load-address (ASLR-slide), берёт `__unwind_info`, `__eh_frame`, `__DATA,__crash_info`.
7. Флаг `byte_104DA39B1` (байт) переключает две ветки:
   - Если выставлен → `strstr(path, ".dylib")` (подтверждение, что путь на dylib).
   - Иначе → сравнение имени с `byte_104DA39B1` как с C-строкой (судя по всему — имя исполняемого в main-bundle).

**Интерпретация**: универсальный Mach-O-descriptor builder для crash/anti-fraud reporter'а — снимает "снимок" каждого загруженного образа. Чтение `__crash_info` выдаёт назначение: туда Apple-ные либы пишут last-exception-message, и crash-reporter'ы стандартно его читают.

Строка `.dylib` по `0x103e9c23c`. Рядом лежащий блоб `0x1048406a8`–`0x104840728` содержит `"SubstrateLoader"`, `"MobileSubstrate"`, `"CydiaSubstrate"`, `"libsubstrate"` — кандидаты, с которыми имя модуля сверяется.

## 3. `sub_1011FE1E8` — детектор Obj-C swizzle

Разобран в [../anti-tamper/README.ru.md](../anti-tamper/README.ru.md#3-детектор-obj-c-swizzle--твиков-sub_1011fe1e8). Кратко:

1. Итерирует `class_copyMethodList(cls, &n)`.
2. Для каждого метода — `dladdr(method_getImplementation(m), &info)`.
3. Три "режекта":
   - `strcasestr(dli_sname, "_logos_method" | ...)` (11-байтовый скрытый маркер).
   - `strcasestr(dli_fname, "/Library/MobileSubstrate/" | ...)` (26-байтовый скрытый маркер).
   - Путь dylib с IMP не начинается с `[NSBundle mainBundle].bundlePath` → метод своизжен из внебандловой dylib.
4. Кросс-проверка по demangled-символу `+[Class method]` / `-[Class method]`, чтобы уверенно парить "исходный класс ↔ свиззлинг".
5. Результат: `NSDictionary *{className: [selector]}`, уходит ad-SDK-ом как fraud-signal.

## Типичный путь обхода

- **`sub_1011FE1E8`**: занулить конечный `[target addObject:]` или вернуть `nil` раньше. Дёшево.
- **`sub_100FC6198`**: вернуть 0 — crash-reporter перестаёт использовать descriptor; пользователь ничего не заметит.
- **`sub_100FC43A8`**: сам по себе не предикат, а инфраструктура — не защита.
