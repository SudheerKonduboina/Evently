import { Spinner } from "../ui/Spinner";

export function RouteLoadingFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center">
      <Spinner size="md" label="Loading view" />
    </div>
  );
}
