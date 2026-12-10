from pydantic import BaseModel, Field


class GpuDevice(BaseModel):
    uuid: str
    name: str
    memory_total_mib: int | None = None
    memory_used_mib: int | None = None
    memory_free_mib: int | None = None
    utilization_percent: int | None = None
    temperature_c: int | None = None
    driver_version: str | None = None


class GpuSnapshot(BaseModel):
    available: bool
    source: str
    captured_at: str
    reason: str | None = None
    devices: list[GpuDevice]


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    runtime_id: str
    model: str = "default"
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = Field(default=0.2, ge=0, le=2)
    max_tokens: int = Field(default=2048, ge=1, le=131072)
    stream: bool = False


class ChatResponse(BaseModel):
    runtime_id: str
    upstream_status: int
    response: dict
