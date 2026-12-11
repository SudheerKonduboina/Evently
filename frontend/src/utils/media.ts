import { envConfig } from "../config/env";

export function resolveMediaUrl(relativeOrAbsolutePath: string | null | undefined): string | null {
  if (!relativeOrAbsolutePath) {
    return null;
  }
  if (
    relativeOrAbsolutePath.startsWith("http://") ||
    relativeOrAbsolutePath.startsWith("https://") ||
    relativeOrAbsolutePath.startsWith("blob:")
  ) {
    return relativeOrAbsolutePath;
  }
  if (relativeOrAbsolutePath.startsWith("/")) {
    return `${envConfig.apiOrigin}${relativeOrAbsolutePath}`;
  }
  return `${envConfig.apiOrigin}/${relativeOrAbsolutePath}`;
}
