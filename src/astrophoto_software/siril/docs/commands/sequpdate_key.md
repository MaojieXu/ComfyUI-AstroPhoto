# sequpdate_key

- **Scriptable:** yes
- **Command index:** [Commands](../Commands.md)

```text
sequpdate_key sequencename key value [keycomment]
sequpdate_key sequencename -delete key
sequpdate_key sequencename -modify key newkey
sequpdate_key sequencename -comment comment
```

Same command as UPDATE_KEY but for the sequence **sequencename**. However, this command won't work on SER sequence

Links: [update_key](update_key.md)
