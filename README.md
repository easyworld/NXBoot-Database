## Simplified Chinese channel (NX Boot 0.23.4+)

New clients and the public mirror use `catalog-sc.bin` ([human-readable index](catalog-sc.json)). Only the unique Simplified Chinese `_sc.zip` from easyworld/hekate is accepted. The same-version compatibility rule must exist before signing. Missing, ambiguous or mutated releases do not replace the previous verified translation. The original `catalog.bin` stays compatible with older clients that reject any change of Hekate origin before they can download a GUI upgrade.

# NXBoot-Database

Public compatibility data for NX Boot. The client reads [catalog.bin](catalog.bin) and checks its Ed25519 signature. [catalog.json](catalog.json) is a human-readable preview only. The [NXBoot repository](https://github.com/easyworld/NXBoot) hosts the source and [test releases](https://github.com/easyworld/NXBoot/releases).

## Data and review

The [offline baseline](HISTORY.md) documents the historical component versions and source evidence added in revision 2. An unlisted version or a range only partly covered by the available support remains unconfirmed.

rules.json contains a positive revision, BOOT0 date / minimum / maximum HOS rows and component / exact version / minimum / maximum HOS rows. Estimates are ranges. An automatic refresh raises the revision once when rules change. Increment it manually for any reviewed overrides. Do not commit private keys. Only trusted administrators should have write access to main or edit Actions secrets.

The scheduled job checks the latest stable Atmosphère and Hekate assets and the highest numeric vX.Y.Z NX Boot test release (including prereleases). It rejects missing hashes, changed assets under an existing version, regressions and conflicting rules. Keep version tags immutable.

For each `vX.Y.Z` release, publish `NXBoot-X.Y.Z-GUI.zip` containing `nxboot/gui.bin` in `easyworld/NXBoot`. The job checks the exact GitHub URL in both catalog formats before publishing. Only the GUI stage updates online. The SD loader `NXBoot.bin` remains the recovery entry.

## Optional private mirror

An operator can set Actions secrets `NXBOOT_SYNC_URL` (an HTTPS endpoint ending in `/_sync`) and `NXBOOT_SYNC_TOKEN` (a dedicated sync token). Leave both unset to skip the step. The workflow sends an empty authenticated POST with redirects disabled. The worker pulls and verifies the public signed data, stages any missing packages and publishes its catalog last. Each run checks the serial and revision to catch stale caches or interrupted transfers. Unchanged files are reused. A mirror failure cannot undo the GitHub publication and is retried on the next run. Keep download credentials, signing material and Cloudflare account credentials separate. No client address is published here.

Runs on ubuntu-latest at :13 and :43 UTC, also manually via Actions → Signed catalog → Run workflow. A push changing rules or generator also triggers checks. Only changed outputs are committed. GitHub may delay scheduled runs or disable them after 60 days of public repository inactivity. Review Actions monthly and re-enable the workflow if disabled, then dispatch it manually. No synthetic activity commits.

## Wire format

Little endian. NXC1, uint32 serial, uint32 embedded database size, uint32 slot count 3. Three 296-byte slots in Atmosphère, Hekate, NX Boot order contain uint32 version (major,minor,patch,zero from high byte), uint32 length, 32 raw SHA-256 bytes and a 256-byte NUL-padded GitHub URL. A zero slot means unavailable. A signed NXD1 database and a 64-byte Ed25519 signature over all preceding bytes follow. NXD1 holds revision, build and rule counts as uint32, then 16-byte records and its own 64-byte signature. Verify using publisher.pem with OpenSSL 3 pkeyutl -verify -rawin. The trust anchor is compiled into the client.

## Automatic rules

Each check queries release metadata. New assets trigger a source check. Manual dispatch repeats verification even for unchanged builds. Hekate requires matching bootloader and Nyx date tables at the release commit, and matching release and FS / exFAT ceilings. Existing nonterminal ranges must stay unchanged. A trailing + only extends to the corroborated highest release. This is an estimate and cannot distinguish minor versions sharing a BOOT0 stamp.

For Atmosphère, the job resolves the actual ZIP build commit, checks ancestry against the release tag, checks the official asset hash and compares the source version header against package3 and the release notes. Each component inherits its preceding minimum as a policy assumption. Possible removal of older firmware support triggers a hold. An unknown, conflicting or replaced release keeps that component on its previous record and fails the run after independent updates have published. Inspect the run summary and update parsers or verify changes if this occurs. No upstream code is executed. A release passing metadata checks still needs hardware testing.

The content version of the database differs from the serial of the signed catalog. A new application release alone does not change the compatibility revision. The verified_commit field identifies the source checked for each supported upstream.
