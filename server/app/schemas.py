from pydantic import BaseModel, Field


class GpuProcess(BaseModel):
    pid: int | None = None
    name: str | None = None
    memory_used_mib: int | None = None


class GpuDevice(BaseModel):
    uuid: str
    name: str
    memory_total_mib: int | None = None
    memory_used_mib: int | None = None
    memory_free_mib: int | None = None
    utilization_percent: int | None = None
    temperature_c: int | None = None
    driver_version: str | None = None
    performance_state: str | None = None
    fan_percent: int | None = None
    power_draw_w: float | None = None
    graphics_clock_mhz: int | None = None
    sm_clock_mhz: int | None = None
    memory_clock_mhz: int | None = None
    pcie_link_generation: int | None = None
    pcie_link_width: int | None = None
    processes: list[GpuProcess] = Field(default_factory=list)
    processes_available: bool = False


class GpuSnapshot(BaseModel):
    available: bool
    source: str
    captured_at: str
    reason: str | None = None
    processes_reason: str | None = None
    devices: list[GpuDevice]


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    runtime_id: str
    model: str = "default"
    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float = Field(default=0.2, ge=0, le=2)
    top_p: float = Field(default=0.95, gt=0, le=1)
    top_k: int = Field(default=40, ge=0, le=1000)
    min_p: float = Field(default=0.05, ge=0, le=1)
    repeat_penalty: float = Field(default=1.0, gt=0, le=2)
    max_tokens: int = Field(default=2048, ge=1, le=131072)
    stream: bool = False


class ChatResponse(BaseModel):
    runtime_id: str
    upstream_status: int
    response: dict
