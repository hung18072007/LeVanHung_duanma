"use client";

import { useState } from "react";

export function DiscoveryThumb({
  src,
  alt,
  fallbackText,
  className = "h-full w-full object-cover",
}: {
  src?: string | null;
  alt: string;
  fallbackText: string;
  className?: string;
}) {
  const [failed, setFailed] = useState(false);

  if (src && !failed) {
    return (
      /* eslint-disable-next-line @next/next/no-img-element */
      <img
        src={src}
        alt={alt}
        onError={() => setFailed(true)}
        className={className}
      />
    );
  }

  return (
    <div className="h-full w-full p-4 flex items-center justify-center text-xs sm:text-sm text-ink-secondary text-center line-clamp-5">
      {fallbackText || "VYRO"}
    </div>
  );
}
