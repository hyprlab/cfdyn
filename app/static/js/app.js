/* cfdyn's client: native ES modules, no dependencies, no build step.
 *
 * The UI kit (../ui/js/kit.js: theme, sidebar drawer, dialogs, settings
 * window, menus) sets up first, then cfdyn's own modules, each of which guards
 * on the elements it needs. restoreDialogs() runs last, once every dialog has
 * registered what it remembers across a reload. The import map in base.html
 * versions every module, so an update is never served from a stale cache. */
import "../ui/js/kit.js";
import "./busy-forms.js";
import "./times.js";
import "./overview.js";
import "./cloudflare.js";
import "./sync.js";
import "./updater.js";
import { reopenHost } from "./host-form.js";
import "./hostnames.js";
import "./unmanaged.js";
import "./reading.js";
import "./syncs.js";
import "./log.js";
import "./options.js";
import "./account.js";
import "./access.js";
import "./configuration.js";
import { restoreDialogs } from "../ui/js/restore.js";
import { openLinked } from "./links.js";

restoreDialogs();
reopenHost();
openLinked();
