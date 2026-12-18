import { Card, SectionHeader, Input, Dropdown, Button } from '../components/ui'

export default function Settings() {
  return (
    <div className="page">
      <SectionHeader eyebrow="Account" title="Settings" description="Manage your profile, alerts, and workspace preferences." />
      <div className="grid">
        <Card className="span-6" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <h3 className="text-h3">Profile</h3>
          <Input label="Full name" defaultValue="Alex Morgan" />
          <Input label="Email" defaultValue="alex@truthscan.example" />
          <div><Button size="sm">Save changes</Button></div>
        </Card>
        <Card className="span-6" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <h3 className="text-h3">Preferences</h3>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="text-caption">Default verdict sensitivity</span>
            <Dropdown
              trigger={<Button variant="secondary" size="sm">Balanced</Button>}
              items={[{ label: 'Strict' }, { label: 'Balanced' }, { label: 'Lenient' }]}
            />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="text-caption">Email alerts</span>
            <Dropdown
              trigger={<Button variant="secondary" size="sm">Weekly digest</Button>}
              items={[{ label: 'Instant' }, { label: 'Daily digest' }, { label: 'Weekly digest' }, { label: 'Off' }]}
            />
          </div>
        </Card>
      </div>
    </div>
  )
}
