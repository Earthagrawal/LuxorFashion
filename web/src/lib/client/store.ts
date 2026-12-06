"use client";

import { useSyncExternalStore } from "react";
import type { CartMandate, IndentMandate, PaymentMandate } from "@/lib/ap2/mandates";
import type { DecisionResult } from "@/lib/agents/decision";
import type { GovernedResult } from "@/lib/bloxchain/treasury";
import type { Step } from "@/lib/agents/orchestrator";

export type BagItem = { sku_id: string; qty: number };

export type Order = {
  id: string;
  createdAt: string;
  indent: IndentMandate;
  cart: CartMandate;
  payment?: PaymentMandate;
  cartHash: string;
  decision: DecisionResult;
  steps: Step[];
  settlement?: GovernedResult;
  status: "quoted" | "settled" | "pending_review" | "watching" | "failed" | "cancelled";
};

export type Watch = {
  id: string;
  sku_id: string;
  name: string;
  target: number;
  createdAt: string;
  indent: IndentMandate;
  lastChecked?: string;
  lastPrice?: number;
  status: "watching" | "executed" | "held";
};

type State = { bag: BagItem[]; orders: Order[]; watches: Watch[] };

const KEY = "luxor.v1";
const empty: State = { bag: [], orders: [], watches: [] };
let state: State = empty;
let loaded = false;
const subs = new Set<() => void>();

function load() {
  if (loaded || typeof window === "undefined") return;
  loaded = true;
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) state = { ...empty, ...(JSON.parse(raw) as State) };
  } catch {
    state = empty;
  }
}

function set(next: Partial<State>) {
  state = { ...state, ...next };
  localStorage.setItem(KEY, JSON.stringify(state));
  subs.forEach((f) => f());
}

export const store = {
  get: () => {
    load();
    return state;
  },
  addToBag(sku_id: string) {
    load();
    const bag = [...state.bag];
    const i = bag.findIndex((b) => b.sku_id === sku_id);
    if (i >= 0) bag[i] = { ...bag[i], qty: Math.min(3, bag[i].qty + 1) };
    else bag.push({ sku_id, qty: 1 });
    set({ bag });
  },
  setQty(sku_id: string, qty: number) {
    set({ bag: state.bag.map((b) => (b.sku_id === sku_id ? { ...b, qty } : b)).filter((b) => b.qty > 0) });
  },
  clearBag: () => set({ bag: [] }),
  upsertOrder(o: Order) {
    load();
    const orders = [o, ...state.orders.filter((x) => x.id !== o.id)].slice(0, 50);
    set({ orders });
  },
  upsertWatch(w: Watch) {
    load();
    set({ watches: [w, ...state.watches.filter((x) => x.id !== w.id)] });
  },
  removeWatch(id: string) {
    set({ watches: state.watches.filter((w) => w.id !== id) });
  },
};

const subscribe = (f: () => void) => {
  subs.add(f);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) {
      loaded = false;
      load();
      f();
    }
  };
  window.addEventListener("storage", onStorage);
  return () => {
    subs.delete(f);
    window.removeEventListener("storage", onStorage);
  };
};

export function useStore<T>(sel: (s: State) => T): T {
  return useSyncExternalStore(subscribe, () => sel(store.get()), () => sel(empty));
}
