# NXBoot-Database

Public compatibility data for NX Boot. The client reads [catalog.bin](catalog.bin) and checks its Ed25519 signature. [catalog.json](catalog.json) is a human-readable preview only. Application test releases and corresponding source live in [NXBoot-Releases](https://github.com/easyworld/NXBoot-Releases).

## Data and review

rules.json contains a positive revision, BOOT0 date / minimum / maximum HOS rows and component / exact version / minimum / maximum HOS rows. Estimates are ranges. Review upstream support statements and test before adding rules or raising limits. Increment revision whenever data changes. Unreviewed releases remain unknown. Do not commit private keys. Only trusted administrators should have write access to main or edit Actions secrets.

The scheduled job checks the latest stable Atmosphère and Hekate assets and the highest numeric vX.Y.Z NX Boot test release (including prereleases). It rejects missing hashes, changed assets under an existing version, regressions and conflicting rules. Keep version tags immutable. Each NX Boot release needs NXBoot-X.Y.Z-GUI.zip containing nxwifi/gui.bin. Only the GUI stage updates online. The SD loader remains the recovery entry.

Runs on ubuntu-latest at :13 and :43 UTC, also manually via Actions → Signed catalog → Run workflow. A push changing rules or generator also triggers checks. Only changed outputs are committed. GitHub may delay scheduled runs or disable them after 60 days of public repository inactivity. Review Actions monthly and re-enable the workflow if disabled, then dispatch it manually. No synthetic activity commits.

## Wire format

Little endian. NXC1, uint32 serial, uint32 embedded database size, uint32 slot count 3. Three 296-byte slots in Atmosphère, Hekate, NX Boot order contain uint32 version (major,minor,patch,zero from high byte), uint32 length, 32 raw SHA-256 bytes and a 256-byte NUL-padded GitHub URL. A zero slot means unavailable. A signed NXD1 database and a 64-byte Ed25519 signature over all preceding bytes follow. NXD1 holds revision, build and rule counts as uint32, then 16-byte records and its own 64-byte signature. Verify using publisher.pem with OpenSSL 3 pkeyutl -verify -rawin. The trust anchor is compiled into the client.

The upstream_hint field captures version mentions from release notes for review only. It never authorizes an installation or launch. Only reviewed rules in the signed binary affect compatibility.
