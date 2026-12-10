# Public shop quality checks

Standard GitHub-hosted runner in this public repository; no paid larger runner.
Only anonymous, published pages on https://www.jesusschmuck.com/ are eligible.
Chrome runs with its sandbox. No production kernel changes or customer credentials.
The worker blocks off-origin requests, non-GET traffic and transactional paths.

WordPress exports approved pending checks at `/wp-json/jsagent-public/v1/visual-queue`.
Each check contains only a public URL, scenario, source digest and public variant data.
The scheduled workflow checks the queue roughly every 15 minutes; GitHub can delay
runs and disables schedules after 60 days without repository activity.
Explicit JSON requests in `requests/<job_id>.json` trigger an on-demand push run.
Results are public, anonymous screenshots and structured checks in `results/<job_id>`.
WordPress imports them with source, job, hash, PNG and revision checks and marks them
as an external worker report. A captured page is not automatically a passed test.

No orders, account pages, drafts, publishing, credentials or customer data belong here.
Full-height screenshots are bounded at 10,000px; omitted areas remain unverified.

The capture subprocess receives only PATH, HOME, locale and temporary-directory
settings. The short-lived GitHub write token exists only in the publishing step.
