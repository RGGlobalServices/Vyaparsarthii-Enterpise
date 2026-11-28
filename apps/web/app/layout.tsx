import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = { title: "VyaparSarthii Enterprise", description: "Retail ERP for Indian businesses" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
