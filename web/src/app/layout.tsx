import type { Metadata } from "next";
import { Cormorant_Garamond, Inter, JetBrains_Mono } from "next/font/google";
import { Nav } from "@/components/Nav";
import { Footer } from "@/components/Footer";
import "./globals.css";

const display = Cormorant_Garamond({ variable: "--font-cormorant", subsets: ["latin"], weight: ["400", "500", "600"], style: ["normal", "italic"] });
const sans = Inter({ variable: "--font-inter", subsets: ["latin"] });
const mono = JetBrains_Mono({ variable: "--font-jetbrains", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Luxor — Agentic Luxury Commerce",
  description:
    "Luxury fashion bought by AI agents you can verify: ENS-discovered merchants, AP2-signed mandates, x402 payments on Hedera, and on-chain spending guardrails with Bloxchain.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${display.variable} ${sans.variable} ${mono.variable}`}>
      <body className="grain min-h-screen antialiased">
        <Nav />
        <main className="mx-auto w-full max-w-[1320px] px-5 pb-24 pt-24 md:px-8">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
