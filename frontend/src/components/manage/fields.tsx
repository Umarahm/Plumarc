import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { ManagedDocument } from "@/lib/api";
import { CLASSIFICATIONS, label, ROLES, type Role } from "@/lib/roles";

export function RoleSelect({ value = "employee" }: { value?: Role }) {
  return (
    <NativeSelect name="role" defaultValue={value} className="w-full">
      {ROLES.map((role) => (
        <NativeSelectOption key={role} value={role}>
          {label(role)}
        </NativeSelectOption>
      ))}
    </NativeSelect>
  );
}

export function DocumentFields({ document }: { document?: ManagedDocument }) {
  return (
    <>
      <label className="flex flex-col gap-2">
        Title
        <Input
          name="title"
          required
          maxLength={200}
          defaultValue={document?.title}
          autoComplete="off"
        />
      </label>
      <label className="flex flex-col gap-2">
        Classification
        <NativeSelect
          name="classification"
          defaultValue={document?.classification ?? "internal"}
          className="w-full"
        >
          {CLASSIFICATIONS.map((value) => (
            <NativeSelectOption key={value} value={value}>
              {label(value)}
            </NativeSelectOption>
          ))}
        </NativeSelect>
      </label>
      <fieldset>
        <legend className="mb-2">Who can open it</legend>
        <div className="grid grid-cols-2 gap-2">
          {ROLES.map((role) => (
            <label key={role} className="flex items-center gap-2">
              <input
                type="checkbox"
                name="roles"
                value={role}
                defaultChecked={document?.roles.includes(role)}
              />
              {label(role)}
            </label>
          ))}
        </div>
      </fieldset>
    </>
  );
}
