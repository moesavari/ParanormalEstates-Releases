# PEHR 0.7.0 — distribution handoff

**Status: prepared, not published.** This branch does not change the live stable
manifest. The approved final standalone build and actual release date are required.
Do not merge a new stable manifest or the website's "Current Release" update until
the release gates are satisfied.

## 1. Final game build (Windows development PC)

- Confirm the exact accepted RC, current tutorial scope and final QA. Freeze changes;
  Z7.1 and Z8 are separate follow-up work.
- In Unreal Project Settings, set the public `ProjectVersion` to `0.7.0` on the
  approved release source. The GitHub configuration checked during prep was stale
  (`0.3.5`); verify the local RC before packaging. Commit/back up the exact source
  and archive the required private project assets.
- Package Windows Shipping from Unreal Engine 5.7 using the accepted configuration,
  excluding debug symbols. Test solo, multiplayer/replication, packaged Steam WAN,
  property performance, the tutorial's supported outcomes and extraction. Confirm
  the outstanding garage-door tutorial issue is accepted or resolved by the director.
- **Standalone launcher compatibility:** the current launcher searches for
  `GhostsVsThieves.exe` and subsequently launches that filename from its installed
  root. Use a compatible standalone package. A Steam-only package named
  `HauntedRobberies.exe` is not interchangeable. If the launcher has since been
  updated locally, verify its actual deployed executable and old launchers before
  altering the compatibility rule. Do not blindly rename a compiled binary.
- Create `PEHR_0.7.0.zip` with the *contents* of the packaged Windows folder at
  the root, not the source project or a parent folder. Use 7-Zip or another
  ZIP64-compatible archiver for multi-GB builds. Confirm the bootstrap executable,
  game directory with Shipping binary, cooked PAK/IoStore data, and prerequisites
  are preserved. Do not include private source, credentials or debug files.
- Keep the previous `PEHR_0.6.5.zip` available.

## 2. Local preflight

Run these commands from the Releases repository on the Windows PC (adjust
`$zip` and `$config` to actual paths). Python 3.9+ is required.

```powershell
$zip = "D:\Releases\PEHR_0.7.0.zip"
$config = "D:\Projects\GhostsVsThieves\Config\DefaultGame.ini"
py -3 tools/prepare_r2_release.py --zip $zip --project-config $config
```

This validates the version, ZIP layout, launcher executable, Shipping binary,
archive CRC and symbol exclusion; it prints the exact SHA-256 and byte count.
No manifest is generated at this stage. This does not replace gameplay QA.

## 3. Upload the immutable package to R2

Existing public distribution pattern:
`https://downloads.grandmishap.com/PEHR_0.7.0.zip`

Use the **existing** R2 bucket backing `downloads.grandmishap.com`. Choose the
same root/object naming convention as `PEHR_0.6.5.zip`. Do not upload the game to
the Git repository, rename an existing release object, or put credentials in Git.

If the existing workflow is AWS CLI, use the R2 S3 endpoint and existing
credential profile. Large files require multipart-capable upload; the AWS CLI
high-level copy command supports multipart transfers. Fill in the actual bucket,
endpoint and profile from Cloudflare (these were not accessible during prep).

```powershell
$bucket = Read-Host "Existing R2 bucket name"
$endpoint = Read-Host "R2 S3 API endpoint (https://ACCOUNT_ID.r2.cloudflarestorage.com)"
$profile = Read-Host "Configured AWS CLI profile"
$key = "PEHR_0.7.0.zip"
aws s3api head-object --bucket $bucket --key $key --endpoint-url $endpoint --profile $profile
# Proceed ONLY if the object does not exist (404/Not Found).
# STOP on an existing object, 403, or any ambiguous failure.
aws s3 cp $zip "s3://$bucket/$key" --endpoint-url $endpoint --profile $profile --content-type application/zip
if ($LASTEXITCODE -ne 0) { throw "R2 upload failed" }
```

Cloudflare's CLI guide: https://developers.cloudflare.com/r2/examples/aws/aws-cli/

## 4. Verify the public object before publishing the manifest

```powershell
py -3 tools/prepare_r2_release.py --zip $zip --project-config $config --verify-public
```

This reads the **whole** public ZIP as a stream, compares bytes and SHA-256
against the exact local archive, and writes a new
`dist/stable-0.7.0.candidate.json` only if verified. If it fails, stop: no placeholder
hash, old ZIP hash, guessed file size, or speculative link belongs in stable.json.
Candidate creation records UTC time; set `publishedAt` to the actual release
time if publication is delayed, and validate the final JSON with the repository
schema. The manifest candidate targets the existing patch-notes page.

## 5. Launch and publish in the correct order

1. Back up the current stable manifest and website commit. The running
   manifest during preparation serves v0.6.5 via the existing CDN.
2. Complete any pre-publication checks, including a fresh install and upgrade using
   a local/test launcher pointed at the candidate manifest. Confirm the installed
   executable starts; do not assume a passing ZIP test proves it runs.
3. Copy the verified candidate to `channels/haunted-robberies/stable.json` on a
   release branch, review the diff, run manifest validation, and merge only when
   release is authorized. Confirm the **raw main manifest** now shows v0.7.0.
4. Test the actual public launcher from a clean install and an existing v0.6.5
   install, confirming update, launch, version and extraction. Stop and roll back
   the manifest if blocked.
5. Publish the prepared portfolio website branch only after the launcher works.
   Replace the patch date label with the real date; check page title, metadata,
   status/build cards, roadmap, launcher link and archived patch notes. Verify
   desktop and mobile. Do not announce Steam availability unless its store page
   is actually public.
6. Upload the actual Windows build to Itch.io (not the launcher) and test the
   channel; publish the 0.7.0 Steam build when authorized. Verify Steam availability
   and playtest status separately.
7. Update Discord and other community channels only when distribution is verified.
   Do not mistake this staged website for a released game.

## 6. Rollback

Keep the old R2 object and original stable manifest unchanged until acceptance.
If needed, revert the manifest publication and website release commit. The old
launcher source only installs a manifest version newer than its installed version,
and copies new files over old files; rollback of already-updated clients may
require a clean reinstall after restoring the prior manifest. Do not overwrite
either versioned ZIP or assume automatic downgrade.

## Verification scope

The preparation tool can be exercised with
`py -3 -m unittest discover -s tools -p test_prepare_r2_release.py`.
These are synthetic package/HTTP tests, not a real game download or package test.
The actual final build ZIP, Cloudflare bucket credentials, and public release
permission were not available here. No R2 upload or live manifest was changed.
