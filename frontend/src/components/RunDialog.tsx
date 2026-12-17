import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { post, errorMessage } from "../lib/api";
import type { InputField, Run } from "../lib/types";
import { cleanInputs, InputFields, type InputValues } from "./InputFields";
import { Alert, Button, Modal, useToast } from "./ui";

export function RunDialog({ workflowId, workflowName, schema, onClose }: { workflowId: string; workflowName: string; schema: InputField[]; onClose: () => void }) {
  const nav = useNavigate();
  const toast = useToast();
  const [values, setValues] = useState<InputValues>({});
  const [error, setError] = useState<string | null>(null);
  const start = useMutation({
    mutationFn: () => post<Run>(`/workflows/${workflowId}/run`, { input: cleanInputs(values) }),
    onSuccess: (r) => { toast.success("Run started"); nav(`/runs/${r.id}`); },
    onError: (e) => setError(errorMessage(e)),
  });
  return (
    <Modal open onClose={onClose} title={`Run “${workflowName}”`} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" form="run-form" loading={start.isPending}>Start run</Button></>}>
      <form id="run-form" onSubmit={(e) => { e.preventDefault(); setError(null); start.mutate(); }} className="space-y-4">
        {error && <Alert tone="red">{error}</Alert>}
        <InputFields schema={schema} values={values} onChange={setValues} />
      </form>
    </Modal>
  );
}
