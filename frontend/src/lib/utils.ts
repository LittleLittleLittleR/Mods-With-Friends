import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

/** Joins class names; a later Tailwind class replaces an earlier one that conflicts with it. */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
