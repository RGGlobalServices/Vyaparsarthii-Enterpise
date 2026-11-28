export const BUSINESS_TYPES = [
  "kirana", "medical", "shoes", "clothes", "electric", "electronics", "liquor", "hardware", "furniture",
] as const;
export type BusinessType = (typeof BUSINESS_TYPES)[number];
