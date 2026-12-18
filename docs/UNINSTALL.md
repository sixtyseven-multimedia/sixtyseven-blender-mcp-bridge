# Uninstall and clean-up

Remove everything the bridge put on your machine, in this order. Nothing here touches your Blender projects.

## 1. Stop the connection

1. In your MCP client or connector, remove the Blender bridge server entry (a STDIO command that starts `dist/stdio.js`, or a tunnel/connector that fronts it). Restart the client.
2. If you run a tunnel client in front of the server, stop it and delete its configuration. The bridge never starts a tunnel itself.
3. In Blender, open the **MCP Bridge** panel in the 3D View sidebar and stop the bridge (the counterpart of "Start MCP Bridge") so the loopback listener closes. Quitting Blender also closes it.

## 2. Remove the Blender add-on

1. Blender → **Edit → Preferences → Add-ons**, find *Blender MCP Bridge* and disable it, then use the drop-down to **Remove**.
2. If you installed it by hand, delete the `blender_chatgpt_bridge` folder from Blender's user `scripts/addons` folder (portable Blender: `<blender>/5.x/scripts/addons`).
3. Restart Blender. The add-on's preferences are discarded with the add-on.

## 3. Delete the token

The bearer token lives in the token file you created for the MCP server (outside the repository), in the add-on preferences (where you used "Generate Token") and, only if you started Blender with `npm run bridge:blender`, in a local `.env` file.
Delete the token file and the `.env` entry. Removing the add-on also removes its preferences and with them the token it accepted.

## 4. Remove files the bridge created in a project

The bridge writes only inside the configured project root and only where documented. To clean a project, delete what you do not want to keep:

| Folder or file | Created by |
| --- | --- |
| `exports/<name>/` | `blender_start_export` |
| `materials/*.json` | `blender_material_library` (`save`) |
| files you named in `blender_save_copy` / `blender_manage_file` | your own copies and `Save As` targets, including `.blend1` backups Blender writes |

Your own `.blend` files are never removed by an uninstall.

## 5. Remove the server and skills

Delete the checkout or the unpacked server package (`dist/`, `node_modules/`). Skill packages live in `dist/skills`; they are removed with it.
To roll back only the skills, see [SKILL_PACKAGE.md](SKILL_PACKAGE.md).

## 6. Verify

- No `blender` process listens on `127.0.0.1` for the bridge port (`netstat -ano | findstr 127.0.0.1`).
- The MCP client no longer lists the Blender tools.
- The token file is gone.
