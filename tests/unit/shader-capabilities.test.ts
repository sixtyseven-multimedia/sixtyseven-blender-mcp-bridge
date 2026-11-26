import { describe, expect, it } from "vitest";
import {
  listShaderCapabilities,
  getShaderCapabilities,
  listShaderCapabilitiesOutput,
  getShaderCapabilitiesOutput
} from "../../src/bridge/shader-capability-schemas.js";
import { TOOL_DEFINITIONS } from "../../src/tools/register-tools.js";

describe("shader capability discovery", () => {
  it("registers both tools as read-only", () => {
    const names = [
      "blender_list_shader_capabilities",
      "blender_get_shader_capabilities"
    ];

    for (const name of names) {
      const matches = TOOL_DEFINITIONS.filter(
        t => t.name === name
      );
      expect(matches).toHaveLength(1);
      if (!matches[0]) throw new Error("Tool missing: " + name);
      expect(matches[0].readOnly).toBe(true);
      expect(matches[0].annotations.readOnlyHint).toBe(true);
      expect(matches[0].annotations.destructiveHint).toBe(false);
      expect(matches[0].operation).toBe(
        name.replace("blender_", "")
      );
    }
  });

  it("validates pagination and exact addressing", () => {
    expect(listShaderCapabilities.parse({})).toEqual({
      offset: 0, limit: 8
    });

    expect(getShaderCapabilities.parse({
      material_name: "Test Material",
      node_name: "Renamed Shader"
    })).toEqual({
      material_name: "Test Material",
      node_name: "Renamed Shader",
      offset: 0,
      limit: 8
    });

    for (const bad of [
      { limit: 0 },
      { limit: 17 },
      { offset: -1 },
      { offset: 100001 },
      { offset: true },
      { limit: null },
      { limit: 1.5 },
      { extra: 1 }
    ]) {
      expect(listShaderCapabilities.safeParse(bad).success)
        .toBe(false);
    }

    for (const bad of [
      {},
      { material_name: "M" },
      { node_name: "N" },
      { material_name: "", node_name: "N" },
      { material_name: "M", node_name: "" },
      { material_name: "M", node_name: "N", value: 1 }
    ]) {
      expect(getShaderCapabilities.safeParse(bad).success)
        .toBe(false);
    }
  });

  it("validates node capability output", () => {
    const item = {
      node_type: "ShaderNodeValue",
      registered: true,
      input_write_supported: false,
      output_write_supported: true
    };

    const result = {
      total: 1, offset: 0,
      next_offset: null, items: [item]
    };

    expect(listShaderCapabilitiesOutput.safeParse({
      ok: true, result
    }).success).toBe(true);

    expect(listShaderCapabilitiesOutput.safeParse({
      ok: true,
      result: {
        ...result,
        items: [{ ...item, registered: "true" }]
      }
    }).success).toBe(false);
  });

  it("validates pagination consistency", () => {
    const item = {
      node_type: "ShaderNodeValue",
      registered: true,
      input_write_supported: false,
      output_write_supported: true
    };

    const items = (count: number) =>
      Array.from({ length: count }, (_, index) => ({
        ...item,
        node_type: "ShaderNode" + index
      }));

    for (const valid of [
      { total: 35, offset: 0, items: items(16), next_offset: 16 },
      { total: 35, offset: 16, items: items(16), next_offset: 32 },
      { total: 35, offset: 32, items: items(3), next_offset: null },
      { total: 35, offset: 35, items: [], next_offset: null },
      { total: 35, offset: 100, items: [], next_offset: null },
      { total: 0, offset: 0, items: [], next_offset: null }
    ]) {
      expect(listShaderCapabilitiesOutput.safeParse({
        ok: true, result: valid
      }).success, JSON.stringify(valid)).toBe(true);
    }

    for (const invalid of [
      { total: 2, offset: 0, items: items(3), next_offset: null },
      { total: 10, offset: 0, items: items(4), next_offset: 0 },
      { total: 10, offset: 0, items: items(4), next_offset: 5 },
      { total: 10, offset: 0, items: items(4), next_offset: null },
      { total: 10, offset: 8, items: items(2), next_offset: 10 },
      { total: 10, offset: 11, items: items(1), next_offset: null },
      { total: 10, offset: 0, items: [], next_offset: 0 },
      { total: 10, offset: 0, items: [], next_offset: null }
    ]) {
      expect(listShaderCapabilitiesOutput.safeParse({
        ok: true, result: invalid
      }).success, JSON.stringify(invalid)).toBe(false);
    }
  });

  it("validates concrete socket capability output", () => {
    const socket = {
      identifier: "Roughness",
      name: "Roughness",
      direction: "INPUT",
      socket_type: "VALUE",
      socket_class: "NodeSocketFloatFactor",
      rna_type: "FLOAT",
      value_type: "FLOAT",
      value: 0.5,
      readable: true,
      constraints: {
        hard_min: 0, hard_max: 1,
        soft_min: 0, soft_max: 1,
        array_length: 0
      },
      enabled: true,
      unavailable: false,
      linked: false,
      rna_readonly: false,
      write_supported: true,
      write_eligible: true,
      blocked_reason: null
    };

    const result = {
      material_name: "Material",
      node_name: "Shader",
      node_type: "ShaderNodeBsdfPrincipled",
      material_editable: true,
      tree_editable: true,
      total: 1,
      offset: 0,
      next_offset: null,
      items: [socket]
    };

    expect(getShaderCapabilitiesOutput.safeParse({
      ok: true, result
    }).success).toBe(true);

    expect(getShaderCapabilitiesOutput.safeParse({
      ok: true,
      result: {
        ...result,
        items: [{
          ...socket,
          linked: true,
          write_eligible: false,
          blocked_reason: "SOCKET_LINKED_OR_UNKNOWN"
        }]
      }
    }).success).toBe(true);

    expect(getShaderCapabilitiesOutput.safeParse({
      ok: true,
      result: {
        ...result,
        total: 2,
        next_offset: 1
      }
    }).success).toBe(true);

    for (const kind of ["STRING", "ENUM"]) {
      const cases = [
        ["A".repeat(4096), true],
        ["A".repeat(4097), false],
        ["\u00e4".repeat(4096), true],
        ["\u{1f415}".repeat(2048), true],
        ["\u{1f415}".repeat(2049), false],
        ["A".repeat(4094) + "\u{1f415}", true],
        ["A".repeat(4095) + "\u{1f415}", false],
        ["", true]
      ] as const;

      for (const [value, expected] of cases) {
        expect(getShaderCapabilitiesOutput.safeParse({
          ok: true,
          result: {
            ...result,
            items: [{
              ...socket,
              socket_type: kind === "STRING" ? "STRING" : "MENU",
              socket_class: kind === "STRING"
                ? "NodeSocketString"
                : "NodeSocketMenu",
              rna_type: kind,
              value_type: kind,
              value,
              constraints: {
                hard_min: null,
                hard_max: null,
                soft_min: null,
                soft_max: null,
                array_length: 0
              }
            }]
          }
        }).success, `${kind}: ${value.length} UTF-16 units`)
          .toBe(expected);
      }
    }

    for (const bad of [
      { total: 0 },
      { total: 2, next_offset: null },
      { next_offset: 1 },
      { material_editable: false },
      { material_editable: null },
      { tree_editable: false },
      { tree_editable: null }
    ]) {
      expect(getShaderCapabilitiesOutput.safeParse({
        ok: true,
        result: { ...result, ...bad }
      }).success).toBe(false);
    }

    for (const bad of [
      { direction: "SIDEWAYS" },
      { value_type: "UNKNOWN" },
      { value: Infinity },
      { write_eligible: "true" },
      { blocked_reason: "INVALID" },
      { write_supported: false },
      { linked: true },
      { linked: null },
      { enabled: false },
      { unavailable: true },
      { rna_readonly: true },
      { rna_readonly: null },
      { blocked_reason: "UNSUPPORTED_CAPABILITY" },
      { write_eligible: false },
      { readable: false },
      {
        readable: false,
        write_eligible: false,
        blocked_reason: "VALUE_NOT_READABLE"
      },
      {
        value: null,
        write_eligible: false,
        blocked_reason: "SOCKET_LINKED_OR_UNKNOWN",
        linked: true
      },
      {
        readable: false,
        value: null
      },
      { value: null },
      { value_type: "COLOR", value: [1, 0, 0] },
      { value_type: "VECTOR", value: [1, 0, 0, 1] },
      { value_type: "INTEGER", value: 0.5 },
      { value_type: "BOOLEAN", value: 1 }
    ]) {
      expect(getShaderCapabilitiesOutput.safeParse({
        ok: true,
        result: {
          ...result,
          items: [{ ...socket, ...bad }]
        }
      }).success).toBe(false);
    }
  });
});
