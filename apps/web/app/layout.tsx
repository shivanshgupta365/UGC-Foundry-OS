import type {Metadata} from 'next';
import './globals.css';
import {AppShell} from '@/components/AppShell';

export const metadata: Metadata = {
  title: 'UGC Foundry OS',
  description: 'Local-first content strategy, production, rendering, export and learning.',
};

export default function RootLayout({children}: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body><AppShell>{children}</AppShell></body></html>;
}
