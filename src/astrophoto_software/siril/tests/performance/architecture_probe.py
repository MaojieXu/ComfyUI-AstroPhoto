"""Instrument the isolated copy only. Never patch the installed software."""

from tune_probes import inject


def configure(bridge, work, variant):
    if variant != "EX-ref":
        raise ValueError("Historical architectures support offline analysis only")
    anchor = "        self.worker = self._receive(check)"
    inject(
        bridge,
        anchor,
        anchor + f"\n        Path({str(work / 'peers.json')!r}).write_text(json.dumps([self.cli._process.pid, self.worker[0]]))",
    )
