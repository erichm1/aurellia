import { describe, expect, it } from "vitest";
import world from "../../content/world.json";
import { bind, type Content, chance, type Link, ladder, search, sortOf } from "../src/admin/wiki/book";
import { ARTICLES } from "../src/admin/wiki/guide";

const files = import.meta.glob<any>("../../content/*.json", { eager: true, import: "default" });
const read = (name: string) => files[`../../content/${name}.json`];
const NAMES = ["monsters", "items", "spells", "quests", "recipes", "enchants", "pets", "store", "achievements", "vip", "wheel", "forge", "refining", "rarities", "gems", "evolution", "bestiary", "raids", "strains", "echoes", "endurance", "ordeals", "tides"];
const tree = read("tree");
const content = {
  ...Object.fromEntries(NAMES.map((name) => [name, read(name)])),
  maps: world.maps, classes: world.vocations, density: 100, tree: { ...tree, size: tree.nodes.length, nodes: tree.nodes.filter(({ kind }: any) => kind === "NOTABLE" || kind === "KEYSTONE") },
} as unknown as Content; // prettier-ignore
const book = bind(content);
const pages = new Set([...book.all.map(({ topic, key }) => `${topic} ${key}`), ...ARTICLES.map(({ key }) => `guide ${key}`)]);
const leads = (link: Link | undefined) => !link || pages.has(`${link.topic} ${link.key}`);

describe("the wiki", () => {
  it("has a page for everything it links to", () => {
    const links = [...book.sources.values(), ...book.uses.values()].flat().map(({ link }) => link);
    const calls = [...book.seen.values()].flat().flatMap((it) => ("calledBy" in it ? [it.calledBy] : []));
    expect([...links, ...calls, ...[...book.wanted.values()].flat()].filter((link) => !leads(link))).toEqual([]);
    expect([...book.sources.keys(), ...book.uses.keys()].filter((key) => !book.items.has(key))).toEqual([]);
    expect([...book.homes.keys(), ...book.seen.keys()].filter((key) => !book.monsters.has(key))).toEqual([]);
    expect(new Set(book.all.map(({ topic, key }) => `${topic} ${key}`)).size).toBe(book.all.length);
  });
  it("knows where a monster lives, and what comes only when it is called", () => {
    expect(book.homes.get("meadow_larva")!.map(({ place }) => place.key)).toEqual(["starter"]);
    const everywhere = content.maps.flatMap(({ spawns }) => spawns).reduce((sum, { amount }) => sum + amount, 0);
    expect([...book.homes.values()].flat().reduce((sum, { amount }) => sum + amount, 0)).toBe(everywhere);
    const lost = content.monsters.filter(({ key }) => !book.homes.has(key) && !book.seen.has(key)).map(({ key }) => key);
    expect(lost.length).toBeLessThan(10);
  });
  it("knows where to get things and what for", () => {
    const arrows = book.sources.get("arrow")!;
    expect(arrows[0]).toMatchObject({ how: "shop", price: expect.any(Number) });
    expect(book.sources.get("copper_ore")!.some(({ how }) => how === "vein")).toBe(true);
    expect(book.uses.get("copper_ore")!.some(({ text, link }) => text === "To make" && link!.key === "copper_bar")).toBe(true);
    expect(book.uses.get("bone_key")!.some(({ link }) => link!.key === "crypt")).toBe(true);
    for (const list of book.sources.values()) for (const { chance: it } of list) expect(it ?? 1).toBeGreaterThan(0);
  });
  it("sorts items and tells the levels of a place", () => {
    expect(["arrow", "training_sword", "copper_ring", "health_potion", "travel_backpack"].map((key) => sortOf(book.items.get(key)!))).toEqual(["Ammunition", "Weapons", "Jewellery", "Potions", "Backpacks"]);
    expect(book.levels("rathmoor")).toBe("Level 305 to 360");
    expect(ladder(content.bestiary, book.monsters.get("meadow_larva")!)!.name).toBe("Harmless");
  });
  it("finds what begins with the words first", () => {
    const names = search(book.all, "osr").map(({ name }) => name);
    expect(names[0]).toBe("Osric, the Keyless Castellan");
    expect(search(book.all, "ARROW")[0].name).toBe("Arrow");
    expect(search(book.all, "  ")).toEqual([]);
    expect(search(book.all, "zzzz")).toEqual([]);
  });
  it("says small chances exactly", () => {
    expect([1_000_000, 450_000, 40_000, 1234, 4].map(chance)).toEqual(["100%", "45%", "4%", "0.12%", "0.0004%"]);
  });
  it.each(ARTICLES.map((it) => [it.title, it] as const))("can write the article %s", (_, article) => expect(article.body(book)).toBeTruthy());
});
