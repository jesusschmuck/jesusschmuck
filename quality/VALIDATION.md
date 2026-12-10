# Live validation – 2026-12-10

Anonymous public home-page capture and WordPress report import succeeded:
https://github.com/jesusschmuck/jesusschmuck/actions/runs/48572753070

Public RUIYI product capture and report import also succeeded:
https://github.com/jesusschmuck/jesusschmuck/actions/runs/48573372219

Both runs used active Chrome sandboxing and fresh anonymous profiles.
Off-origin requests and POST requests were blocked. No shop credentials were used.
Public admin/checkout/off-origin target requests are rejected by the bridge.

A successful capture is distinct from passed variant assertions. The RUIYI page
had no eligible selection-help links, so those checks remained not_verified.
Screenshots are bounded to 10,000px; omitted areas remain unverified.

Scheduled queue reading is active from the default-branch workflow. GitHub may
delay scheduled runs; WordPress imports available results using WP-Cron.
