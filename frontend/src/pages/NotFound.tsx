import { ButtonLink } from "@/components/ui";

export default function NotFound() {
  return (
    <div className="container-page py-24 text-center">
      <p className="eyebrow mb-3">404</p>
      <h1 className="mb-4 text-5xl">This page took a wrong step</h1>
      <p className="mb-8 text-text">The address does not exist. Let’s get you back on track.</p>
      <ButtonLink to="/" arrow>Go home</ButtonLink>
    </div>
  );
}
