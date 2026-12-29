import type { ReactNode } from "react";

interface Props {
  title: string;
  onClose: () => void;
  className?: string;
  children: ReactNode;
}

export function Window({ title, onClose, className = "", children }: Props) {
  return (
    <section className={`panel window ${className}`} role="dialog" aria-label={title}>
      <header>
        <h2>{title}</h2>
        <button onClick={onClose}>Close</button>
      </header>
      {children}
    </section>
  );
}
