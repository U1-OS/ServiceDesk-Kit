import React, { useEffect, useRef } from "react";
import { IconClose } from "./Icons";

export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="x-backdrop" onClick={onClose} role="presentation">
      <div
        ref={ref}
        className="x-modal"
        style={wide ? { width: "min(680px, 100%)" } : undefined}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="x-modal-head">
          <h2>{title}</h2>
          <button type="button" className="x-btn sm" onClick={onClose} aria-label="Close">
            <IconClose size={14} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
