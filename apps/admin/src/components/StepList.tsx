/** The steps of a task: drag (mouse or keyboard) to reorder. */
import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from '@dnd-kit/core';
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import type { ReactNode } from 'react';

function Row({
  id,
  number,
  noun,
  children,
}: {
  id: string;
  number: number;
  noun: string;
  children: ReactNode;
}) {
  const { attributes, listeners, setNodeRef, transform, transition } = useSortable({ id });
  return (
    <li
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className="mb-3 rounded-xl border border-ink/15 bg-white p-4"
    >
      <button
        type="button"
        className="mb-2 min-h-11 cursor-grab rounded-lg px-2 text-sm font-semibold hover:bg-ink/5"
        aria-label={`Move ${noun.toLowerCase()} ${number}`}
        {...attributes}
        {...listeners}
      >
        ⠿ {noun} {number}
      </button>
      {children}
    </li>
  );
}

export function StepList<T extends { uid: string }>({
  steps,
  onChange,
  render,
  noun = 'Step',
}: {
  noun?: string;
  steps: T[];
  onChange: (steps: T[]) => void;
  render: (step: T, index: number) => ReactNode;
}) {
  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );
  const end = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return;
    const index = (id: unknown) => steps.findIndex((s) => s.uid === id);
    onChange(arrayMove(steps, index(active.id), index(over.id)));
  };
  return (
    <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={end}>
      <SortableContext items={steps.map((s) => s.uid)} strategy={verticalListSortingStrategy}>
        <ol>
          {steps.map((step, i) => (
            <Row key={step.uid} id={step.uid} number={i + 1} noun={noun}>
              {render(step, i)}
            </Row>
          ))}
        </ol>
      </SortableContext>
    </DndContext>
  );
}
