import { Field, Input, Select, Textarea } from "./ui";
import type { InputField } from "../lib/types";

export type InputValues = Record<string, string>;

/** Renders a form for a workflow's declared inputs. Values are kept as strings; the server validates and coerces. */
export function InputFields({ schema, values, onChange }: { schema: InputField[]; values: InputValues; onChange: (v: InputValues) => void }) {
  if (!schema.length) return <p className="text-sm text-slate-500">This workflow takes no inputs.</p>;
  return (
    <div className="space-y-4">
      {schema.map((f) => {
        const set = (v: string) => onChange({ ...values, [f.name]: v });
        const label = `${f.label || f.name}${f.required ? "" : " (optional)"}`;
        return (
          <Field key={f.name} label={label}>
            {(id) => f.type === "text" ? <Textarea id={id} rows={4} required={f.required} value={values[f.name] ?? ""} onChange={(e) => set(e.target.value)} />
              : f.type === "boolean" ? <Select id={id} required={f.required} value={values[f.name] ?? ""} onChange={(e) => set(e.target.value)}><option value="">-</option><option value="true">Yes</option><option value="false">No</option></Select>
              : <Input id={id} type={f.type === "number" ? "number" : "text"} step="any" required={f.required} value={values[f.name] ?? ""} onChange={(e) => set(e.target.value)} />}
          </Field>
        );
      })}
    </div>
  );
}

export function cleanInputs(values: InputValues): InputValues {
  return Object.fromEntries(Object.entries(values).filter(([, v]) => v !== ""));
}
