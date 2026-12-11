import { z } from "zod";
import { H8_FIELDS } from "./h8-fields.js";

export const operationBinding = {
  operation_id: z.string().min(1).max(H8_FIELDS.MAX_OPERATION_ID).regex(/^[A-Za-z0-9_-]+$/),
  expected_session_id: z.uuid()
};
