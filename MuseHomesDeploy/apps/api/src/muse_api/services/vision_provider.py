"""Optional AWS Rekognition adapter for a configured Muse property vision model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class PropertyVisionProvider(Protocol):
    def classify_property_image(self, contents: bytes) -> list[dict[str, Any]]: ...

    def extract_document_text(self, contents: bytes) -> list[str]: ...


@dataclass
class RekognitionProvider:
    """Calls a custom Rekognition model; generic labels are not treated as property facts."""

    project_version_arn: str
    region_name: str | None = None
    client: Any | None = None

    def _client(self) -> Any:
        if self.client is None:
            import boto3

            self.client = boto3.client("rekognition", region_name=self.region_name)
        return self.client

    def classify_property_image(self, contents: bytes) -> list[dict[str, Any]]:
        if not self.project_version_arn:
            raise RuntimeError("A trained property vision model ARN is required.")
        response = self._client().detect_custom_labels(
            ProjectVersionArn=self.project_version_arn,
            Image={"Bytes": contents},
        )
        return list(response.get("CustomLabels", []))

    def extract_document_text(self, contents: bytes) -> list[str]:
        response = self._client().detect_text(Image={"Bytes": contents})
        return [
            str(item["DetectedText"])
            for item in response.get("TextDetections", [])
            if item.get("Type") == "LINE" and item.get("DetectedText")
        ]

