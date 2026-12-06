import { Suspense } from "react";

import { NotesHome } from "@/components/notes/NotesHome";

export default function NotesPage() {
  return (
    <Suspense fallback={null}>
      <NotesHome />
    </Suspense>
  );
}
