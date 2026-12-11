import { z } from "zod";
import {
  commonOutputSchema,
  materialNameSchema
} from "./schemas.js";

const pagination = {
  offset: z.number().int().min(0).max(100000).default(0),
  limit: z.number().int().min(1).max(16).default(8)
};

export const listShaderCapabilities = z.object(
  pagination
).strict();

export const getShaderCapabilities = z.object({
  material_name: materialNameSchema,
  node_name: materialNameSchema,
  ...pagination,
  include_authoring: z.boolean().optional()
}).strict();

const valueType = z.enum([
  "FLOAT", "INTEGER", "BOOLEAN", "VECTOR",
  "COLOR", "STRING", "ENUM", "SHADER",
  "UNSUPPORTED"
]);

const constraints = z.object({
  hard_min: z.number().finite().nullable(),
  hard_max: z.number().finite().nullable(),
  soft_min: z.number().finite().nullable(),
  soft_max: z.number().finite().nullable(),
  array_length: z.number().int().nonnegative().nullable()
});

const nodeCapability = z.object({
  node_type: z.string(),
  registered: z.boolean(),
  input_write_supported: z.boolean(),
  output_write_supported: z.boolean()
});

const socketCapability = z.object({
  identifier: z.string(),
  name: z.string(),
  direction: z.enum(["INPUT", "OUTPUT"]),
  socket_type: z.string(),
  socket_class: z.string(),
  rna_type: z.string().nullable(),
  value_type: valueType,
  value: z.union([
    z.number().finite(),
    z.boolean(),
    z.string().max(4096),
    z.array(z.number().finite()).max(4),
    z.null()
  ]),
  readable: z.boolean(),
  constraints,
  enabled: z.boolean().nullable(),
  unavailable: z.boolean().nullable(),
  linked: z.boolean().nullable(),
  rna_readonly: z.boolean().nullable(),
  write_supported: z.boolean(),
  write_eligible: z.boolean(),
  blocked_reason: z.enum([
    "AMBIGUOUS_IDENTIFIER",
    "MATERIAL_NOT_EDITABLE",
    "NODE_TREE_NOT_EDITABLE",
    "SOCKET_UNAVAILABLE",
    "SOCKET_LINKED_OR_UNKNOWN",
    "NO_DEFAULT_VALUE",
    "RNA_READONLY_OR_UNKNOWN",
    "UNSUPPORTED_CAPABILITY",
    "VALUE_NOT_READABLE"
  ]).nullable()
}).superRefine((socket, ctx) => {
  const reject = (field: string, message: string) => {
    ctx.addIssue({
      code: "custom",
      path: [field],
      message
    });
  };

  if (socket.write_eligible !== (socket.blocked_reason === null)) {
    reject("blocked_reason", "Eligibility and blocking reason disagree");
  }

  if (socket.write_eligible && (
    !socket.write_supported ||
    !socket.readable ||
    socket.enabled !== true ||
    socket.unavailable !== false ||
    socket.linked !== false ||
    socket.rna_readonly !== false ||
    socket.rna_type === null ||
    socket.identifier.length === 0
  )) {
    reject("write_eligible", "Required write conditions not satisfied");
  }

  if (socket.readable !== (socket.value !== null)) {
    reject("readable", "Readability and value disagree");
  }

  if (socket.readable) {
    const value = socket.value;
    let valid = false;

    switch (socket.value_type) {
      case "FLOAT":
        valid = typeof value === "number";
        break;
      case "INTEGER":
        valid = typeof value === "number" && Number.isInteger(value);
        break;
      case "BOOLEAN":
        valid = typeof value === "boolean";
        break;
      case "STRING":
      case "ENUM":
        valid = typeof value === "string" && value.length <= 4096;
        break;
      case "VECTOR":
        valid = Array.isArray(value) && value.length === 3;
        break;
      case "COLOR":
        valid = Array.isArray(value) && value.length === 4;
        break;
      case "SHADER":
      case "UNSUPPORTED":
        valid = false;
        break;
    }

    if (!valid) {
      reject("value", "Value does not match declared value type");
    }
  }
});

const page = <T extends z.ZodType>(item: T) =>
  z.object({
    total: z.number().int().nonnegative(),
    offset: z.number().int().nonnegative(),
    next_offset: z.number().int().nonnegative().nullable(),
    items: z.array(item).max(16)
  }).superRefine((page, ctx) => {
    const remaining = Math.max(0, page.total - page.offset);
    const count = page.items.length;

    if (count > remaining) {
      ctx.addIssue({
        code: "custom",
        path: ["items"],
        message: "Page exceeds remaining item count"
      });
    }

    if (remaining > 0 && count === 0) {
      ctx.addIssue({
        code: "custom",
        path: ["items"],
        message: "Non-terminal page must make progress"
      });
    }

    const end = page.offset + count;
    const expectedNext = end < page.total ? end : null;

    if (page.next_offset !== expectedNext) {
      ctx.addIssue({
        code: "custom",
        path: ["next_offset"],
        message: "Invalid continuation offset"
      });
    }
  });

export const listShaderCapabilitiesOutput =
  commonOutputSchema.extend({
    result: page(nodeCapability).optional()
  });

export const getShaderCapabilitiesOutput =
  commonOutputSchema.extend({
    result: page(socketCapability).extend({
      material_name: z.string(),
      node_name: z.string(),
      node_type: z.string(),
      material_editable: z.boolean().nullable(),
      tree_editable: z.boolean().nullable(),
      authoring_supported: z.boolean().optional()
    }).superRefine((result, ctx) => {
      for (const [index, socket] of result.items.entries()) {
        if (
          socket.write_eligible &&
          (
            result.material_editable !== true ||
            result.tree_editable !== true
          )
        ) {
          ctx.addIssue({
            code: "custom",
            path: ["items", index, "write_eligible"],
            message: "Material and node tree must be editable"
          });
        }
      }
    }).optional()
  });
