import {SectionClient} from '@/components/SectionClient';
import {AutomationStudio} from '@/components/AutomationStudio';

export default async function SectionPage({params, searchParams}: {params: Promise<{section: string}>; searchParams: Promise<Record<string, string | string[] | undefined>>}) {
  const {section} = await params;
  const query = await searchParams;
  if (section === 'automations') return <AutomationStudio/>;
  return <SectionClient section={section} openNew={query.new === '1'}/>;
}
