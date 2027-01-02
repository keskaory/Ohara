import "@fontsource-variable/inter";
import "@fontsource-variable/manrope";
import "@fontsource-variable/source-serif-4/standard.css";
import "./globals.css";
import "./night.css";
import Header from "./header";

export const metadata = { title: "Ohara" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="night" suppressHydrationWarning>
      <body><Header />{children}</body>
    </html>
  );
}
