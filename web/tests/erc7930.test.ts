import { describe, expect, it } from "vitest";
import { decodeList, decodeOne, encodeEvm } from "@/lib/ens/erc7930";

describe("ERC-7930", () => {
  it("matches the EIP mainnet example", () => {
    const hex = encodeEvm(1, "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045");
    expect(hex).toBe("0x00010000010114d8da6bf26964af9d7eed9e03e53415d37aa96045");
    const d = decodeOne(hex);
    expect(d.chainReference).toBe("1");
    expect(d.address).toBe("0xd8da6bf26964af9d7eed9e03e53415d37aa96045");
  });

  it("matches the ENSIP-25 ERC-8004 registry example", () => {
    expect(encodeEvm(1, "0x8004A169FB4a3325136EB29fA0ceB6D2e539a432")).toBe(
      "0x000100000101148004a169fb4a3325136eb29fa0ceb6d2e539a432",
    );
  });

  it("encodes Base and native chain identifiers", () => {
    expect(encodeEvm(8453, "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")).toBe(
      "0x0001000002210514833589fcd6edb6e08f4c7c32d4f71b54bda02913",
    );
    expect(encodeEvm(1, null)).toBe("0x00010000010100");
  });

  it("decodes the ENSIP-31 concatenated example", () => {
    const list = decodeList(
      "0x00010000010114a0b86991c6218b36c1d19d4a2e9eb0ce3606eb480001000002210514833589fcd6edb6e08f4c7c32d4f71b54bda0291300010000010100",
    );
    expect(list.map((e) => e.chainReference)).toEqual(["1", "8453", "1"]);
    expect(list[2].address).toBeNull();
  });

  it("rejects the whole record when any entry is malformed", () => {
    expect(() => decodeList("0x00010000010114a0b86991c6218b36c1d19d4a2e9eb0ce3606eb48000100")).toThrow();
    expect(() => decodeOne("0x0002000001011400")).toThrow();
  });
});
