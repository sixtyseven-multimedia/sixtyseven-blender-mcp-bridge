# Blender Bridge skill packages

The local server loads bridge-skill-package/1 from dist/skills using bridge-skill-index/1.
The files are English MIT content. The index lists 19 draft packages (`bridge-basics` 0.5.0-draft; the others 0.1.0-draft to 0.3.0-draft). Drafts are not Owner-approved releases.

Each package contains SKILL.md, skill.manifest.json and optional references/*.md.
The manifest orders its keys as format, name, version, description, license, language, provenance, bridge_reference, requires and files.
The requires object contains min_bridge_protocol, tools, optional_tools and skills in that order. Each file entry records path, bytes and sha256.
File bytes are UTF-8 with LF, no BOM and one final LF. Serialize JSON with two spaces, in schema order, followed by LF.
To calculate package_sha256, sort ASCII file paths by bytes and hash their concatenated path, NUL, lowercase file SHA-256 and LF. Include the manifest itself.
The index binds release and source commit to sorted package names, versions, digests, byte and file counts, and each Owner approval.
The server fails closed if the index is invalid and evaluates per-package availability once at startup.

The private server requires a release tree protected against unauthorized write access. File and index hashes detect inconsistency, not an attacker with write access to the entire release tree. Release signing is a separate product decision.

## Owner-controlled release

An Owner runs the following on an exact, clean reviewed checkout with the locked dependencies installed. Record the emitted commit, tree and index digest in the release record. An agent build or a matching approvals.json entry alone does not constitute a release.

    npm run package:skill-server -- VERSION COMMIT

The script builds from an empty dist directory and emits a separate artifact directory and SHA-256 inventory. Install Node dependencies from the enclosed lockfile using the existing package provisioning flow. The installed files never require Git, Toolbox, B.R.A.I.N. or Blender for skill retrieval.

The current private main reported protected:false. Protection/Rules detail requests returned HTTP 403. Verify enforced Owner review and required checks separately before public release. CODEOWNERS alone does not enforce approval.

## Installation and rollback

Verify the artifact inventory. With only the Node server stopped, stage its dist beside the active dist on the same volume. Record the file-level inventory with previouslyPresent flags and rename the active dist to its rollback name before promoting the staged dist. To restore, retire the new dist and rename the intact rollback directory back. Files and directories missing before installation are absent again after rollback. Keep the existing Add-on, tunnel configuration and token configuration.

## Local revocation

Set BLENDER_SKILLS_BLOCKLIST to comma-separated names, name@version entries, or sha256:<64 lowercase hex>. An unset or exactly empty value disables the list. ASCII spaces and tabs around entries are trimmed. Empty entries, duplicates, malformed values, more than 64 entries, more than 120 characters per entry or more than 4096 bytes total cause startup refusal. Valid unknown entries are allowed. Restart the existing STDIO server or its tunnel process to apply a change.
