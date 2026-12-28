"""Make a shipped model file anonymous (owner 2026-11-21: nobody who opens the program's files should learn which
model it is). A GGUF file carries plain-text metadata (« general.name = LFM3 VL 2B », a Hugging Face link, the maker's
name…). This blanks those value strings IN PLACE — same length, so every offset stays and the model loads exactly the
same. It keeps « general.architecture », which llama.cpp needs to run the model and cannot be removed.

python tools/hide_model.py <file.gguf> [more.gguf ...]      strips the files in place (use on a COPY, not the dev model)
"""
import struct
import sys
from pathlib import Path

# value strings blanked (the key itself stays): everything that names the model, its maker, its origin or its licence
BLANK = {
    "general.name", "general.basename", "general.finetune", "general.size_label", "general.author",
    "general.organization", "general.version", "general.description", "general.url", "general.doi",
    "general.uuid", "general.repo_url", "general.source.url", "general.source.repo_url", "general.source.huggingface",
    "general.license", "general.license.name", "general.license.link",
}
# any general.base_model.* string and general.tags (« liquid », « lfm »…) are blanked too; languages are kept


def strip(path: Path) -> list:
    data = bytearray(path.read_bytes())
    assert data[:4] == b"GGUF", f"{path} is not a GGUF file"
    pos = 8  # magic + version
    tc, kc = struct.unpack_from("<QQ", data, pos)
    pos += 16
    done = []

    def read_str():
        nonlocal pos
        n, = struct.unpack_from("<Q", data, pos)
        pos += 8
        s = bytes(data[pos:pos + n])
        at = pos
        pos += n
        return s, at, n

    def skip_value(t):
        nonlocal pos
        fixed = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
        if t == 8:
            return [read_str()]
        if t == 9:  # array
            et, = struct.unpack_from("<I", data, pos)
            pos += 4
            cnt, = struct.unpack_from("<Q", data, pos)
            pos += 8
            out = []
            for _ in range(cnt):
                out += skip_value(et)
            return out
        pos += fixed[t]
        return []

    for _ in range(kc):
        key, _, _ = read_str()
        key = key.decode("utf-8", "replace")
        t, = struct.unpack_from("<I", data, pos)
        pos += 4
        strs = skip_value(t)
        hide = key in BLANK or key.startswith("general.base_model.") or key == "general.tags"
        if hide:
            for _s, at, n in strs:
                data[at:at + n] = b" " * n  # same length: offsets unchanged, the model still loads
                done.append(key)
    path.write_bytes(data)
    return done


def main():
    for a in sys.argv[1:]:
        p = Path(a)
        done = strip(p)
        print(f"{p.name}: blanked {len(done)} metadata string(s): {sorted(set(done))}")


if __name__ == "__main__":
    main()
