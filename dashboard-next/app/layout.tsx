import type { Metadata } from "next";
import { Plus_Jakarta_Sans, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import "./globals.css";
import Sidebar from "@/components/layout/Sidebar";
import TopNav from "@/components/layout/TopNav";
import LiveTradeToaster from "@/components/notifications/LiveTradeToaster";

const plusJakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  weight: ["300", "400", "500", "600", "700", "800"],
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  weight: ["400", "500", "600", "700", "800"],
  display: "swap",
});

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  variable: "--font-heading",
  weight: ["500", "600", "700"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "ProfitMax v6 — Algo Trading Dashboard",
  description:
    "Institutional quantitative algorithmic trading platform for Indian markets (NSE) with ML signal scoring, walk-forward validation, and automated risk sentinels.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`dark ${plusJakarta.variable} ${jetbrainsMono.variable} ${spaceGrotesk.variable}`}
    >
      <body className="antialiased font-sans" suppressHydrationWarning>
        <div className="flex h-screen overflow-hidden bg-bg-primary">
          <Sidebar />
          <div className="flex-1 flex flex-col overflow-hidden">
            <TopNav />
            <main className="flex-1 overflow-y-auto">
              <div className="p-6 max-w-[1600px] mx-auto">{children}</div>
            </main>
          </div>
        </div>
        {/* Global Real-Time Trade Popup Notifications (Left-side floating with audio) */}
        <LiveTradeToaster />
      </body>
    </html>
  );
}
