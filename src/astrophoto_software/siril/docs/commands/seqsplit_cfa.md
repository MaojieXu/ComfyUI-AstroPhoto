# seqsplit_cfa

- **Scriptable:** yes
- **Command index:** [Commands](../Commands.md)

```text
seqsplit_cfa sequencename [-prefix=]
```

Same command as SPLIT_CFA but for the sequence **sequencename**.

The output sequences names start with the prefix "CFA_" and a number unless otherwise specified with **-prefix=** option.

*Limitation:* the sequence always outputs a sequence of FITS files, no matter the type of input sequence

Links: [split_cfa](split_cfa.md)
