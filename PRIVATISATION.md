# Public + Internal Documentation (Privatisation)

This document describes how the repository serves two websites from a single
source tree, what to configure on Cloudflare and GitHub, and what to check
before and after making the repository private.

## Architecture

| Site | URL | Audience | Content |
|---|---|---|---|
| Public docs | https://neurowaves-docs.pages.dev | Everyone | Internal content stripped at build time |
| Internal docs | https://neurowaves-docs-internal.pages.dev | @nyu.edu Google logins (Cloudflare Access) | Full content |
| CTP slides | https://neurowaves-ctp-slides.pages.dev | Everyone | Replaces the old github.io deployment |

One repository, one source tree, two Sphinx builds:

* Public build: `sphinx-build -b html docs/source _build/public`
* Internal build: `sphinx-build -b html -t internal docs/source _build/internal`

The GitHub Actions workflow `.github/workflows/deploy-docs-cloudflare.yml`
runs both builds, verifies that no internal content leaks into the public
output, and deploys each build to its own Cloudflare Pages project.
Pushes to `main` are production deployments. Pushes to `add-privatisation`
are preview deployments at `add-privatisation.<project>.pages.dev`.

## How to write internal content

Inside any page (partially private page):

    Public text here.

    .. only:: internal

       Internal text here (indented under the directive).

    Public text continues here.

Entirely private pages, either naming convention works:

* Put the file in a folder named `internal`, for example
  `docs/source/8-meg-operations/internal/passwords.rst`
* Or give the file a name containing `internal-only`, for example
  `docs/source/8-meg-operations/vendor-contacts-internal-only.rst`

Then reference such pages ONLY from a toctree wrapped in `.. only:: internal`
(see the example at the bottom of `docs/source/index.rst`). Files excluded
from the public build but referenced from an unwrapped toctree cause build
warnings.

Two test pages exist for verification and as copy-paste templates:

* `docs/source/privatisation-test/mixed-page.rst` (in both builds, with an
  internal section in the middle)
* `docs/source/privatisation-test/internal-only-page.rst` (internal build only)

They contain the canary string `NEURO-INTERNAL-CANARY`, which the workflow
greps for: the build fails if the canary ever appears in the public output.
Keep these two pages, they are the permanent regression test of the split.

Rules:

1. Never rely on CSS/JavaScript hiding for privacy. Only `.. only:: internal`
   and the exclude patterns are safe, because the public HTML then physically
   does not contain the text.
2. Two subtle leak vectors are handled and must stay handled: the public
   build disables `_sources/` (raw .rst copies used by "View page source",
   they would contain the internal text), and the workflow keeps the Sphinx
   build cache (`.doctrees`, pickles that also contain the internal text)
   outside the deployed folders. The CI leak check fails the build if either
   reappears, and it greps binary files too. Do not re-enable
   `html_copy_source` for the public build.
3. The repository itself must be private, otherwise the internal source text
   is readable on GitHub regardless of the website split.
4. Do not add truly sensitive content until the internal site is verified to
   be behind Cloudflare Access (checklist below).

## Login switcher between the two sites

The public build loads `_static/variant-public.js`, which adds an
"NYU internal docs (login)" link in the sidebar; it opens the same page on the
internal site (the first click per month goes through the NYU Google login).
The internal build loads `_static/variant-internal.js`, which shows a purple
banner with a link back to the public version of the same page. The variant
choice happens in `conf.py` via `html_js_files`, so each site only activates
its own script (both files ship with both sites, they contain nothing
sensitive). The scripts derive the other site's host by string replacement,
which also works on branch preview URLs. If custom domains are introduced
later, update the mapping in both scripts together.

A page that exists only internally has no public counterpart, so its
"public version" link lands on a 404 there; that is expected.

## One-time setup

### A. Cloudflare account, token, GitHub secrets

1. Create a free account at https://dash.cloudflare.com/sign-up (any email;
   you can add teammates later under Manage Account > Members).
2. Get the Account ID: log in to https://dash.cloudflare.com, select the
   account; the Account ID is shown in the right sidebar of the account
   home page (also visible under Workers & Pages > Overview).
3. Create an API token: My Profile (top right icon) > API Tokens >
   Create Token > Create Custom Token:
   * Token name: `github-actions-pages-deploy`
   * Permissions: `Account` | `Cloudflare Pages` | `Edit`
   * Continue to summary > Create Token, copy the token value.
4. In GitHub, repo Settings > Secrets and variables > Actions >
   New repository secret, add:
   * `CLOUDFLARE_API_TOKEN` = the token
   * `CLOUDFLARE_ACCOUNT_ID` = the account ID

### B. First deploy (from the add-privatisation branch)

1. Push the branch. The workflow "Docs build and deploy (Cloudflare Pages)"
   runs; it creates the Pages projects automatically on first run.
2. Check the run summary for the URLs:
   * https://add-privatisation.neurowaves-docs.pages.dev
   * https://add-privatisation.neurowaves-docs-internal.pages.dev
3. At this point BOTH are still publicly reachable. That is expected; the
   test pages contain no secrets. Access protection comes next.

### C. Zero Trust: protect the internal project

1. Go to https://one.dash.cloudflare.com (Zero Trust). On first visit choose
   a team name, for example `neurowaves` (gives login URL
   `neurowaves.cloudflareaccess.com`), and pick the Free plan (up to 50
   users; it may ask for a payment method, nothing is charged on Free).
2. Cloudflare dashboard > Workers & Pages > `neurowaves-docs-internal` >
   Settings > find "Access policy" > Enable access policy.
   This protects preview URLs (`*.neurowaves-docs-internal.pages.dev`).
3. To also protect the production URL: select Manage on that policy (or go
   to Zero Trust > Access > Applications), open the application that was
   created for the project, Configure, and in the Public hostname entry
   REMOVE the wildcard `*` from the Subdomain field (so it covers
   `neurowaves-docs-internal.pages.dev` itself), save. If it complains about
   the name, adjust the Application name slightly.
4. Back in Workers & Pages > Settings, select "Enable access policy" again so
   preview deployments are covered too. End state: the Access application
   protects both `neurowaves-docs-internal.pages.dev` and
   `*.neurowaves-docs-internal.pages.dev`.
5. Do NOT enable any Access policy on `neurowaves-docs` or
   `neurowaves-ctp-slides` (they stay public).

### D. Google login restricted to @nyu.edu

1. Create the OAuth client (free, any Google account):
   * https://console.cloud.google.com > create a project (name:
     `neurowaves-docs-access`).
   * APIs & Services > OAuth consent screen: User Type `External`, fill app
     name and contact emails, no extra scopes, save. Set Publishing status to
     "In production" (otherwise only test users can log in).
   * APIs & Services > Credentials > Create Credentials > OAuth client ID >
     Web application:
       * Authorized JavaScript origins: `https://<team>.cloudflareaccess.com`
       * Authorized redirect URIs:
         `https://<team>.cloudflareaccess.com/cdn-cgi/access/callback`
     (replace `<team>` with your Zero Trust team name)
   * Copy the Client ID and Client Secret.
2. Zero Trust > Settings > Authentication > Login methods > Add new >
   Google. Paste Client ID and Client Secret. Save. Use "Test" to verify.
3. Zero Trust > Access > Applications > the internal docs application >
   edit:
   * Policies: edit the auto-created policy (or add one): Action `Allow`,
     Include > selector `Emails ending in` > value `@nyu.edu`.
     Optionally add another Include rule `Emails` listing specific external
     collaborators.
   * Authentication / login methods for the application: enable Google.
     Disable "One-time PIN" if you want Google logins only (with OTP enabled
     it is still restricted to @nyu.edu emails, it is just a second way to
     prove address ownership).
   * Session duration: for example 1 month, so people are rarely re-prompted.

### E. Verification checklist (all on the branch, before merging)

* [ ] Public preview loads with no login.
* [ ] Public preview: page "Privatisation Test: Mixed Page" shows only the
      public paragraphs, no warning box, and searching the site for
      "NEURO-INTERNAL-CANARY" finds nothing.
* [ ] Public preview: `.../privatisation-test/internal-only-page.html`
      returns 404 and no "Internal Only" section exists in the sidebar.
* [ ] Internal preview redirects to `<team>.cloudflareaccess.com`, offers
      Google, and an @nyu.edu account gets in.
* [ ] Internal preview: mixed page shows the warning box, internal-only page
      exists in the sidebar under "Internal Only".
* [ ] A personal (non @nyu.edu) Google account is rejected.
* [ ] The GitHub Actions leak check step passed in the workflow run.

## Cutover checklist (merge to main and go private)

1. Merge `add-privatisation` into `main`. The workflow deploys production:
   check https://neurowaves-docs.pages.dev and
   https://neurowaves-docs-internal.pages.dev (Access login).
2. Optionally run the CTP slides workflow once manually (Actions >
   "Deploy CTP Presentation to Cloudflare Pages" > Run workflow) and confirm
   https://neurowaves-ctp-slides.pages.dev works.
3. Make the repository private: GitHub repo Settings > General > Danger Zone
   > Change visibility > Private.
4. Give every lab member / student contributor access: repo Settings >
   Collaborators and teams. Anyone cloning over HTTPS now needs a PAT or SSH
   key; existing clones keep working after they authenticate.
5. Read the Docs: the project can no longer build (Community only builds
   public repos). In https://readthedocs.org project admin, delete the
   `neurowaves` project (or leave it temporarily; it serves the last public
   build until deleted). Announce the new URL.
6. Delete the now useless workflows on main:
   * `.github/workflows/readthedocs-daily-build-trigger.yml`
   * `.github/workflows/readthedocs-manual-build.yml`
   (the daily schedule inside deploy-docs-cloudflare.yml replaces them)
7. Update stale references in the content when convenient (see audit below):
   RTD badge and PDF links on the homepage and README, absolute
   `neurowaves.readthedocs.io/...` links inside pages, release-asset PDF
   download links, `:github-file:` links.
8. Watch GitHub Actions usage for the first month: private repos consume
   the free 2000 minutes/month quota (Settings > Billing and licensing).
   Biggest consumers: `test_pipelines.yml` (macOS minutes are billed at
   roughly 10x, Windows at roughly 2x), `report-generation-all-website.yml`
   (LaTeX on every push to main and every PR), the daily empty-room
   dashboard, and the two daily docs builds. If the quota gets tight:
   drop macOS/Windows from the test matrix, make report generation
   `workflow_dispatch` plus weekly, or buy extra minutes / GitHub Team.

## Audit: what breaks when the repository goes private, and the fix

| Item | Impact when private | Status / fix |
|---|---|---|
| Read the Docs build and neurowaves.readthedocs.io | RTD Community cannot build private repos; site goes stale then dead | Replaced by Cloudflare Pages; delete RTD project at cutover (step 5) |
| CTP slides on github.io (GitHub Pages) | GitHub Pages is unavailable on private repos on the Free plan; site taken down | Workflow rewritten to deploy to Cloudflare Pages (`deploy-ctp-slides.yml`); share the new URL with students |
| Homepage image loaded from raw.githubusercontent.com in `0-neurowaves-lab-presentation.rst` | Broken image for public visitors | FIXED on this branch: now uses the local `/graphic/main.jpg` |
| Same raw.githubusercontent image in `README.rst` (README is also included into the docs homepage) | Broken image on GitHub for non-members and on the site homepage | To fix at cutover: point it to `docs/source/graphic/main.jpg` (renders on GitHub) and stop relying on it inside the site, or drop the README include from `index.rst` |
| RTD badge + Actions badges in README/homepage | Badges 404 for anonymous visitors | Remove/replace at cutover (step 7) |
| PDF links to GitHub release `v-report-docs` (homepage, training, SOP pages, 7 links) | Release assets of private repos are not downloadable anonymously | Keep for internal readers; for public readers host the public-variant PDFs on the site later (for example copy them into `_static/pdf/` during the build) |
| 23 `:github-file:` links + 1 direct blob link | Link targets 404 for viewers without repo access | Decide per link: acceptable for internal audience, or copy the files into the docs output with `:download:` |
| Absolute `https://neurowaves.readthedocs.io/en/latest/...` self-links inside pages (operational protocol, processes, contribution pages) | Point at the dead RTD site | Rewrite to relative `:doc:`/`:ref:` links at cutover |
| Contribution guide mentions the RTD PR check | Outdated instructions | Update text at cutover |
| `sync-gcal.yml` on the self-hosted MEG Workstation runner | Keeps working; self-hosted minutes are free; private repos are actually the recommended setup for self-hosted runners | No action |
| Empty-room dashboard workflow (Box secrets, commits to repo) | Keeps working; commits with GITHUB_TOKEN do not retrigger deploys | Covered by the daily 06:00 UTC schedule in the new workflow |
| GitHub Actions minutes become metered | 2000 free min/month | Monitor; see cutover step 8 |
| `docs/source/_static/blender-models/neuron/` contains `neuron.bin` (56 MB) and `neuron.blend` (64 MB) | Cloudflare Pages rejects files over 25 MiB; the workflow strips them, so the embedded 3D neuron viewer on the SQUID technology overview page will not load its geometry on the Pages sites | Options: re-export the Verge3D scene with compression, host the two files on Cloudflare R2 (free tier) and point `neuron.html` to them, or accept the broken viewer; `neuron.blend` is the Blender source and is never needed by the website |
| Moodle submodule (`training/moodle`, public repo) | Unaffected; docs build does not use it | No action |
| Git LFS rule for `*.fif` | No `.fif` files currently tracked | No action |
| `.env` at repo root | Not tracked by git (verified) | Keep it untracked |

## Costs

* Cloudflare Pages, all three projects: free (static hosting, unlimited
  bandwidth; limits: 25 MiB/file, 20k files/deployment, well within budget).
* Cloudflare Zero Trust / Access: free up to 50 distinct users, then
  7 USD/user/month, or move the internal site behind Google IAP on Cloud Run
  if the whole campus ever needs access.
* Google OAuth client: free.
* GitHub private repo: free; Actions 2000 min/month free, then paid.
