# Примитивы обфускации строк

Три одноразово-ленивых процедуры расшифровки строк:

```c
// паттерн вызывающего
if (!atomic_load(&flag)) {
    decrypt(dst_bss, src_rodata, length);
    atomic_store(1, &flag);
}
// ... дальше читаем dst_bss ...
```

Все ключи выводятся из одного compile-time константы `0xDEADBEEF`. Офлайн-расшифровка достаточна — см. `scripts/decrypt_paths.py`.

*English: see [obfuscation.md](obfuscation.md).*

## Вариант A — `sub_101004EB0`

По dword:
```
for i in range(0, n & ~3, step=...):
    d = LE32(src + i) ^ 0xDEADBEEF
    LE32(dst + i) = ror32(d, 23)     # ((d << 9) | (d >> 23)) & 0xFFFFFFFF
```
Прогресс индекса специально запутан: `v5 = ((2·v5) & 8) + (v5 ^ 4)`, даёт последовательность 4, 8, 12, 8, 12, 8, ... — дешёвый трюк против простого чтения дизасма. В итоге всё равно проходится каждый dword, выровненный на 4, до `length`.

Хвост (`length % 4 != 0`): `dst[v3] = src[v3] ^ ((0xDEADBEEF >> v7) & 0xFF)`, `v7` шагает по +8 на итерации.

## Вариант B — `sub_101004F68` (CBC-цепочка)

```
prev = 0
for i in dwords:
    cur = LE32(src + i)
    LE32(dst + i) = prev ^ cur ^ 0xDEADBEEF
    prev = cur
```

Хвост такой же, как в A.

## Вариант C — `sub_101005020` (LCG-поток)

```
state = 0xDEADBEEF
for i in dwords:
    state = (134775813 * state + 1) & 0xFFFFFFFF
    LE32(dst + i) = LE32(src + i) ^ state
```

`134775813` — известный LCG-множитель из Turbo Pascal / Delphi. Хвост использует `(state >> (8·k)) & 0xFF`.

## Форма вызывающего

Все три зовутся как `decrypt(dst, src, length)` с:
- `dst` — буфер в `.bss` / `.data`, куда ляжет plaintext,
- `src` — указатель в `.rodata` (в этом бинаре в диапазоне `0x103B*` / `0x103E*`),
- `length` — compile-time immediate.

Ветка `len >= 4` обрабатывает 4-байтные куски; хвост добирает остаток. Оба decompiler'а прекрасно видят точный `length`, потому что он — inline immediate в инструкции вызова. Именно это делает восстановление plaintext'ов тривиальным.
