// Must run before schemas are created by ext-apps (strict CSP disallows eval).
import { config } from "zod/v4";
config({ jitless: true });
