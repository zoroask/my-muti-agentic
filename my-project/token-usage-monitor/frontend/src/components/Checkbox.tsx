interface CheckboxProps {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
}

export default function Checkbox({ label, checked, onChange }: CheckboxProps) {
  return (
    <label className="flex w-fit items-center gap-2 py-1 text-sm text-text cursor-pointer">
      <input
        type="checkbox"
        checked={checked}
        onChange={e => onChange(e.target.checked)}
        className="h-4 w-4 accent-accent cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg"
      />
      <span>{label}</span>
    </label>
  )
}
