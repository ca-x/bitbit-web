# Bitbit public release operations

`ca-x/bitbit-web` owns discovery, builds, verification and publication. Run only from
its current `main` on disposable GitHub-hosted Ubuntu 24.04 runners. The source
repository needs no Actions workflow, dispatch credential or write access.

## Select one candidate

Commit exactly one line to [`scripts/promotion/candidate.txt`](scripts/promotion/candidate.txt)
on protected public `main`: the stable tag, one space, the reviewed 40-character
lowercase source commit ID and a final LF. No URLs, credentials or private review
records. Review this change like a workflow change. This file selects the only
pair eligible for publication; it does **not** authorize publication. A source tag
is a request, not a trust anchor. Source-side paid rulesets are not required.

## First run: a full check without a tag

Pre-create **source-read** here. Choose **Selected branches and tags** with
exactly one **branch** named `main` (not a tag or wildcard). Add only these
**environment secrets**, not repository-wide secrets:

- `SOURCE_REPOSITORY`: source identifier in `owner/name` form, without a URL or `.git`.
- `SRC_DEPLOY_KEY`: dedicated unencrypted SSH private key. Register its public
  key as a deploy key on the source repository **without** write access.

For unattended scans, do not require human review of `source-read`. Restrict who
can change public `main`, the workflows, environment settings and source `main`.
The check does not require a branch ruleset, a `release` environment, reviewers,
registry access or age keys. With the workflows on public `main`:

```sh
read -r tag revision < scripts/promotion/candidate.txt
gh workflow run release.yml --repo ca-x/bitbit-web --ref main -f mode=check -f revision="$revision"
```

`check` is the default. With no tag, it fetches the source `main` tip, detaches at
that commit and uses it as `SOURCE_SHA`, not the public workflow SHA. Optionally
supply `-f tag=vX.Y.Z` to check a stable tag and `-f revision=...` to require an
exact 40-character lowercase commit. Never pass credentials or a source URL as
inputs. Inputs and run titles are public.

Only a fresh `check main <commit>` on the current public workflow commit counts
for publication. Its latest matching run must be attempt 1 with successful
`guard` and `build` and skipped `recheck` and `publish`. Blank or
tagged checks are diagnostic only. Re-check after either main changes. Complete
the private acceptance and distribution reviews before creating the source tag.

The read-only build job frees disk before installing native dependencies, runs
version, advisory and script checks, Rust formatting, tests, server E2E, Clippy,
native release and CLI checks, then a cold web/server Docker build. It cleans
Cargo targets between builds. The bundle step tests Compose health, native
transfers, restart with persistent data, sync and offline audit. The final checks
compare the delivery to the checkout and independently validate the package.
There is **no artifact upload, release or image push** in check mode. The existing
`Website` workflow separately listens for successful `Release` runs, including
checks; it may build and deploy the public website.

## Enable direct publication by the maintainer

1. Protect public `main` against deletion and force pushes. Protect public `v*`
   against updates and deletion with no bypass or exclusions; enable immutable
   releases. Restrict source writes and never move source tags. The version in
   the source tree must agree. Review all changes to this pipeline and its trust
   settings. Keep both main branches fixed throughout publication.
2. Pre-create **release** with the same exact `main` branch policy and disable
   administrator bypass. No required reviewers on either environment. Creating
   the matching source tag after a successful check requests publication directly;
   there is no second human confirmation. Do not use a real tag as a test.
3. Generate a dedicated age X25519 key pair offline (`age-keygen -o identity.txt`
   in a protected directory outside any checkout). Set `RELEASE_AGE_RECIPIENT` to
   the `age1…` public recipient as a **source-read environment variable**. Set
   `RELEASE_AGE_KEY` to just the `AGE-SECRET-KEY-1…` line as a **release environment
   secret**. Do not include comments. Protect the identity and recipient settings;
   anyone with the identity can read retained ciphertext. Do not rotate during a run.
4. Allow the public repository's built-in workflow token to dispatch Actions and
   the publisher to create tags, releases and packages. Grant the publisher access
   to the target GHCR package and arrange public visibility; verify anonymous pull
   access after first publication. Make this the only writer for version tags.
   No personal token or source repository API token is used.

## Discovery, publication and recovery

`watch.yml` scans every 15 minutes (schedules may be delayed) and can also be run
manually. This is **not** the no-tag check: it can request real releases.

```sh
gh workflow run watch.yml --repo ca-x/bitbit-web --ref main
```

Only the selected stable `vX.Y.Z` is considered. Other tags never trigger a
request. Discovery peels annotated tags and checks the pin and source `main`
ancestry. A separate job without source credentials checks the pin and successful
check history before dispatching `release.yml` on public `main`. Existing public
tags and recorded publish requests (including failures) suppress repeat dispatch.
Conflicting pins are rejected. Actions history is finite. Keep tags immutable
even after history expires. Both manual and automatic publish runs require the
same pin, successful check and exact source `main` tip, not merely an ancestor.

A publish build follows the same checks. No plaintext candidate or build cache is
uploaded. The one-day Actions artifact contains only age ciphertext. Its size,
run ID, release tag, commit pin and digests are not secrets. A separate read-only job
requires all handoff digests and rechecks the exact source tag, pin and main tip.
Only the final publisher has the `release` environment and write access.
Do not use **Re-run jobs**.

The publisher checks the artifact ID, ZIP and ciphertext digests, decrypts on a
fresh runner, then rechecks the exact package SHA-256, both checksum lists,
archive paths, regular-file sizes, build metadata, license pins, ELF architecture,
Docker/OCI image, layer contents and public labels. It never executes a delivered
program or starts the container. The public tag `vX.Y.Z` reserves the **public
main commit**, not the source commit. It pushes only `ghcr.io/ca-x/bitbit:X.Y.Z`
and creates a GitHub Release with only `bitbit-X.Y.Z-linux-amd64.tar.gz` and
`SHA256SUMS`. The client is inside the archive. No floating registry tag is moved.

A failed request before reservation can be retried with a **new dispatch** using
the original pin, after fixing the cause:

```sh
gh workflow run release.yml --repo ca-x/bitbit-web --ref main \
  -f mode=publish -f tag=vX.Y.Z -f revision=REPLACE_WITH_ORIGINAL_COMMIT
```

Existing tags, releases (including drafts), images, unverifiable registry
responses and a changed public main stop the run. Git and GHCR do not provide a
cross-service transaction or a conditional Docker push. If any write succeeded,
stop and reconcile privately. Do not delete, move or overwrite a version to retry.

## Diagnostics and maintenance

Private commands have a minimal environment, closed fd 3 and discarded output.
Use the fixed failed step name and reproduce that phase privately. Never enable
runner or step debug logging, upload private diagnostics or add shared caches.
The build runs trusted source and dependencies with network and Docker access;
log suppression and environment filtering do not sandbox hostile code. Source
checkout uses a pinned GitHub SSH host key and deletes the deploy key before
checkout. Only the public publisher can write packages or repository contents.

Run local checks from the public repository root (Python 3.12+, Git, Bash,
`actionlint`). Tests use synthetic archives, disposable Git objects and mocked
service calls; they require no secrets, Docker daemon or network.

```sh
bash -n scripts/promotion/build.sh
actionlint .github/workflows/release.yml .github/workflows/watch.yml
python3 -B scripts/promotion/test_promotion.py -v
```

Review intentional license, file list, Docker layout or SSH host key changes
before updating pins and positive/negative fixtures. Never relax validation to
make an unknown artifact pass.

## Independent desktop releases

The desktop track does not select or publish a server version. Review `scripts/desktop/candidate.txt`
(`X.Y.Z <source SHA>`), the immutable source pin on `build/desktop-X.Y.Z`, notice pins and the
workflow on public `main`. Run `gh workflow run desktop.yml --ref main -f platform=all` (or a
single OS). Only use successful first-attempt native jobs. Download both `client-<os>-<arch>`
artifacts into a fresh directory per platform. Use `python3 -B scripts/desktop/verify.py <os> <dir>`
to check the exact contents, executable format, CPU and licenses and write `SHA256SUMS`.
Compare both hashes with the build logs and test against a released server before publishing.

For each OS (`windows`, `macos`, `linux`), use a separate stable `vX.Y.Z-<os>` tag at the
reviewed source revision privately and the corresponding successful build workflow commit publicly.
Upload only the two archives and `SHA256SUMS` to the public draft; verify uploaded digests,
then publish with `--latest=false`, never as a prerelease. Keep `Latest` for the server.
The release event requests a `Website` run on main. For a manual refresh run
`gh workflow run pages.yml --ref main`. Both localized pages and `clients.json` (schema 1)
come from the same verified public artifacts. Check all three and compare the live download URLs
and digests. A partial or mismatched attachment set must fail the build, not replace the live snapshot.
