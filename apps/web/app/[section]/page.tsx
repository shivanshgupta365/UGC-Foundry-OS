import {SectionClient} from '@/components/SectionClient';
import {AutomationStudio} from '@/components/AutomationStudio';
import {CalendarSurface, ProductIntakeSurface, PublicationsSurface, SocialAccountsSurface} from '@/components/ProductionSurfaces';

export default async function SectionPage({params, searchParams}: {params: Promise<{section: string}>; searchParams: Promise<Record<string, string | string[] | undefined>>}) {
  const {section} = await params;
  const query = await searchParams;
  if (section === 'automations') return <AutomationStudio/>;
  if (section === 'product-intake') return <ProductIntakeSurface/>;
  if (section === 'social-accounts') return <SocialAccountsSurface/>;
  if (section === 'publications') return <PublicationsSurface/>;
  if (section === 'calendar') return <CalendarSurface/>;
  return <SectionClient section={section} openNew={query.new === '1'}/>;
}
