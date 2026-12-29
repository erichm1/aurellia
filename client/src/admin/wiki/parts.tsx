// Small things that all pages of the wiki are made of.
import { createContext, Fragment, type ReactNode, useContext, useState } from "react";
import type { Element, Goods, ItemEntry } from "../../net/api";
import { capital, Coins, ItemIcon } from "../../ui/items";
import { LookView } from "../../ui/LookView";
import type { Book, Link } from "./book";

export const Opened = createContext<Book>(null!);
export const useBook = () => useContext(Opened);

export const addressOf = ({ topic, key }: Pick<Link, "topic" | "key">) => `#/wiki/${topic}/${key}`;

export const Go = ({ to, children }: { to: Link; children?: ReactNode }) => <a href={addressOf(to)}>{children ?? to.name}</a>;

/** An item with its picture, and how many of them. */
export function Thing({ item, amount }: { item: string; amount?: ReactNode }) {
  const book = useBook();
  return (
    <span className="thing">
      <ItemIcon sprite={book.items.get(item)?.sprite ?? "satchel"} />
      {amount !== undefined && amount !== 1 && <span>{amount} ×</span>}
      <Go to={book.link.item(item)} />
    </span>
  );
}

export function Things({ goods }: { goods: Goods[] | undefined }) {
  if (!goods?.length) return <>nothing</>;
  return (
    <span className="things">
      {goods.map(({ item, quantity }) => (
        <Thing key={item} item={item} amount={quantity} />
      ))}
    </span>
  );
}

export const Beast = ({ monster, zoom = 0.6 }: { monster: string; zoom?: number }) => {
  const look = useBook().monsters.get(monster)?.look;
  return look ? <LookView look={look} zoom={zoom} fit={zoom > 1 ? 200 : undefined} /> : null;
};

export const Gold = ({ gold }: { gold: number }) => (gold ? <Coins gold={gold} /> : <>nothing</>);

export const Of = ({ element }: { element: Element | undefined }) => <span className={`element ${(element ?? "PHYSICAL").toLowerCase()}`}>{capital(element ?? "PHYSICAL")}</span>;

/** "Fire −20%" of a monster that takes less, and more, damage from something. */
export function Resists({ resist }: { resist: Partial<Record<Element, number>> | undefined }) {
  const all = Object.entries(resist ?? {}).filter(([, value]) => value) as [Element, number][];
  if (!all.length) return <>All damage counts in full</>;
  return (
    <span className="things">
      {all
        .sort((a, b) => a[1] - b[1])
        .map(([element, value]) => (
          <span key={element}>
            <Of element={element} /> <strong className={value < 0 ? "text-success" : "text-danger"}>{100 - value}%</strong>
          </span>
        ))}
    </span>
  );
}

export function List({ links }: { links: Link[] }) {
  return links.map((link, i) => (
    <Fragment key={`${link.topic} ${link.key}`}>
      {i > 0 && ", "}
      <Go to={link} />
    </Fragment>
  ));
}

/** A table without the wrapping it always needs. An empty heading is for pictures; one that begins with # is for numbers. */
export function Rows({ heads, children, className = "" }: { heads: string[]; children: ReactNode; className?: string }) {
  return (
    <div className="table-responsive">
      <table className={`table table-hover ${className}`}>
        <thead>
          <tr>
            {heads.map((head, i) => (
              <th key={head || i} className={head.startsWith("#") ? "number" : undefined}>
                {head.replace("#", "")}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

const STEP = 60;

/** Shows the first of many, and more when asked. */
export function Some<T>({ of, children }: { of: T[]; children: (some: T[]) => ReactNode }) {
  const [most, setMost] = useState(STEP);
  return (
    <>
      {children(of.slice(0, most))}
      {of.length > most && (
        <div>
          <button className="btn btn-sm btn-outline-secondary" onClick={() => setMost(most + 4 * STEP)}>
            Show more ({of.length - most} left)
          </button>
        </div>
      )}
    </>
  );
}

export const needsLevel = (item: ItemEntry) => item.level_required ?? 1;
export const seconds = (ms: number) => `${Number((ms / 1000).toFixed(1))} s`;
