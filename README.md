# Static resume deployment

This directory is a separate GitHub Pages project. It contains a snapshot of the
Django resume template and static assets under `source/`; the original Django
repository is not modified. The build uses only Python's standard library and
publishes only resources referenced by the rendered page and its CSS.

## Build and validate

From this directory, run:

```sh
python3 build_static.py
python3 build_static.py --check
```

The build writes `dist/index.html`, `dist/.nojekyll`, and the required files
under `dist/static/`. It translates the template's Django static tags, checks
that referenced assets exist, verifies in-page links, and rejects leftover
Django template syntax. To build directly from a local Django checkout instead
of the committed snapshot, pass its project root:

```sh
python3 build_static.py --source-project ../my_cv
```

When updating the Django page for a future deployment, refresh the tracked
template and static-asset snapshot in `source/` before pushing. Generated
`dist/` files are not used as the Action's source; the workflow rebuilds and
validates them on every deployment.

## Deploy

The workflow in `.github/workflows/deploy.yml` runs on pushes to `main` and
manual dispatch. It uses the official GitHub Pages Actions and uploads only
`dist/`. No Python/Django server, database, build dependencies, or repository
secrets are required.

The website's assets use root-based `/static/...` paths, intended for the
account-level site `https://mmalizadgan.github.io` in the
`mmalizadgan/mmalizadgan.github.io` repository. Do not publish this project
from a `/my_cv/` project-site subpath.

Before creating a repository, confirm the authenticated `gh` account and
inspect whether the target repository already exists. If it is absent, these
commands create the local commit and remote repository, then push the `main`
branch (they are instructions only; this project does not push):

```sh
cd /path/to/practice5/github-pages-deploy
gh auth status
git init -b main
git add .
git commit -m "Prepare static resume website"
gh repo create mmalizadgan/mmalizadgan.github.io --public
git remote add origin https://github.com/mmalizadgan/mmalizadgan.github.io.git
git push -u origin main
```

If that repository already exists, inspect its current contents first. Do not
use force-push; reconcile existing history/content before pushing.

After the first push, open the target repository's **Settings → Pages** and
select **GitHub Actions** as the build and deployment source. The workflow
uses the `github-pages` deployment environment and the required `pages: write`
and `id-token: write` permissions.

## Static-site behavior and limitations

- Google Fonts, Bootstrap, Font Awesome, jQuery, and Bootstrap JavaScript
  continue to load from their existing HTTPS CDNs; these require a network
  connection in the visitor's browser. The Google Fonts CSS2 URL is corrected,
  and small-screen heading sizes are adjusted to prevent horizontal overflow.
- Contact-form submissions are handed to the visitor's configured email
  application using `mailto:`. GitHub Pages cannot send email or process form
  submissions on a server.
- No downloadable resume document was present in the Django project's static
  files. The Resume button therefore requests one by email rather than linking
  to a missing file.
- The source template referred to a missing favicon and a missing
  `nftmarketplace.jpg`. The favicon link is omitted; the NFT portfolio item
  uses the existing marketplace screenshot asset.
- Placeholder Facebook and LinkedIn links are omitted because no valid profile
  URLs were supplied.
