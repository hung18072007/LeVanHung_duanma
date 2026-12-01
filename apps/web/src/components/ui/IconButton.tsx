"use client";

import { motion, type HTMLMotionProps } from "framer-motion";
import { forwardRef } from "react";

import { cn } from "@/lib/utils";

export interface IconButtonProps extends Omit<HTMLMotionProps<"button">, "children"> {
  "aria-label": string;
  variant?: "ghost" | "surface" | "primary";
  size?: "sm" | "md" | "lg";
  children: React.ReactNode;
}

const VARIANT_MAP = {
  ghost: "bg-transparent text-ink-secondary hover:text-ink-primary hover:bg-white/10",
  surface: "bg-elevated text-ink-primary border vyro-border hover:border-brand-indigo/60",
  primary: "bg-brand-indigo text-white hover:bg-brand-indigo/90 shadow-md shadow-brand-indigo/25",
} as const;

const SIZE_MAP = {
  sm: "h-8 w-8 rounded-lg",
  md: "h-10 w-10 rounded-xl",
  lg: "h-12 w-12 rounded-2xl",
} as const;

export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(
  ({ className, variant = "ghost", size = "md", children, ...props }, ref) => (
    <motion.button
      ref={ref}
      type="button"
      whileTap={{ scale: 0.94 }}
      className={cn(
        "inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-indigo/70 disabled:opacity-50",
        VARIANT_MAP[variant],
        SIZE_MAP[size],
        className
      )}
      {...props}
    >
      {children}
    </motion.button>
  )
);

IconButton.displayName = "IconButton";
