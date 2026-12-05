import { useState } from "react";
import { Alert, Button, Card, CardBody, CardHeader, Input, Textarea } from "../../components/ui";

const EMPTY = { title: "", description: "" };

export default function TaskForm({ onSubmit }) {
  const [values, setValues] = useState(EMPTY);
  const [titleError, setTitleError] = useState(null);
  const [submitError, setSubmitError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const handleChange = (e) => setValues((v) => ({ ...v, [e.target.name]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!values.title.trim()) {
      setTitleError("Title is required");
      return;
    }
    setTitleError(null);
    setSubmitError(null);
    setSubmitting(true);
    try {
      await onSubmit({ title: values.title.trim(), description: values.description.trim() || null });
      setValues(EMPTY);
    } catch (err) {
      setSubmitError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card>
      <CardHeader title="New task" description="Add something to your list." />
      <CardBody>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4">
          {submitError && <Alert variant="danger">{submitError}</Alert>}
          <Input
            name="title"
            label="Title"
            placeholder="What needs doing?"
            value={values.title}
            onChange={handleChange}
            error={titleError}
          />
          <Textarea
            name="description"
            label="Description"
            placeholder="Optional details"
            value={values.description}
            onChange={handleChange}
          />
          <div className="flex justify-end">
            <Button type="submit" loading={submitting}>
              Add task
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
