import { SKULL_COLORS, SKULL_SAYS, SKULL_SHAPE, type Skull as Kind } from "../game/pvp";

/** The mark of somebody who has attacked players, or nothing. */
export function Skull({ kind }: { kind: Kind | undefined }) {
  if (!kind) return null;
  const [fill, edge] = SKULL_COLORS[kind];
  return (
    <svg className="skull" viewBox="-1 -1 18 18" role="img" aria-label={`${kind} skull`}>
      <title>{SKULL_SAYS[kind]}</title>
      <path d={SKULL_SHAPE} fill={edge} stroke={edge} strokeWidth="2" strokeLinejoin="round" fillRule="nonzero" />
      <path d={SKULL_SHAPE} fill={fill} fillRule="evenodd" />
    </svg>
  );
}
