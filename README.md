# postfiatd TxQ transaction queue: fee escalation, limits, ordering, retries

Technical record of the `TxQ` transaction queue in postfiatd, pinned to
`postfiatorg/postfiatd` commit
`0085a1ff885d6a446369cf73a4430f75af22be55`: fee-level computation and
quadratic fee escalation, series rescue, fee-metrics updates, queue size
and per-account limits, admission and blocker rules, full-queue
eviction, replacement pricing, fee ordering with parent-hash tie-break,
drain order, retry counts and penalties, and expiry. Every claim cites
the pinned upstream text by file and line; no upstream code is included
in this repository.

## Contents

- `evidence/2026-12-27-txq/REPORT.md` — the analysis, claim by claim
  with pinned `path:line` anchors.
- `evidence/2026-12-27-txq/INDEX.md` — one row per harness case.
- `evidence/2026-12-27-txq/harness/model.py` — stdlib-Python synthetic
  decision model of the queue rules, 60 cases. It does not execute
  postfiatd; ledger and transactor outcomes are inputs (see REPORT.md).
- `evidence/2026-12-27-txq/logs/harness.json`, `logs/harness.log` —
  unedited output of the recorded run, including the full SHA-256 digest.
- `evidence/2026-12-27-txq/scripts/verify-upstream-pin.sh` — checks a
  read-only upstream checkout against the pin by file digest and anchor
  line; reads text only, executes no upstream code.
- `evidence/2026-12-27-txq/clean-clone-transcript.txt` — clean-clone
  rerun record with byte-identical harness output.
- `evidence/2026-12-27-txq/MANIFEST.sha256` — digests of the seven
  evidence files above.
- `ci-evidence.md` — local verification record and hosted CI status.

## How to run

```sh
python3 evidence/2026-12-27-txq/harness/model.py /tmp/harness.json
diff evidence/2026-12-27-txq/logs/harness.json /tmp/harness.json
cd evidence/2026-12-27-txq && sha256sum -c MANIFEST.sha256
evidence/2026-12-27-txq/scripts/verify-upstream-pin.sh /path/to/postfiatd-checkout
```

The harness prints one line per case, the pass count, and the full
SHA-256 digest of the canonical case results, and exits non-zero on any
failure.
