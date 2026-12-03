import Link from "next/link";

/** An orange tile with one arc: the plum arc, and a boundary around what you may see. */
export function Brand() {
  return (
    <Link href="/" className="inline-flex items-center gap-2 rounded-sm text-base font-semibold">
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden="true">
        <rect width="24" height="24" rx="6" className="fill-brand" />
        <path
          d="M6 17a6.5 6.5 0 0 1 12 0"
          fill="none"
          stroke="#fff"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <circle cx="12" cy="8" r="2" fill="#fff" />
      </svg>
      Plumarc
    </Link>
  );
}
