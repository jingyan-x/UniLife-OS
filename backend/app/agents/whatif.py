import asyncio

from pydantic_ai import Agent, UsageLimits

from ..models.contracts import SimulationOutcome, SimulationRequest
from ..tools.documents import read_text
from ..tools.whatif_simulator_engine import simulate_snapshot


async def add_advice(result, models, emit=None):
    try:
        advisor = Agent(
            models.strong,
            instructions="依据给定的确定性前后对照给学生一条具体取舍建议。无需重算或生成指标。",
        )
        prompt = result.model_dump_json()
        if emit is None:
            advice = await asyncio.wait_for(
                advisor.run(prompt, usage_limits=UsageLimits(request_limit=2)), 45
            )
            result.advice = advice.output
        else:

            async def stream_advice():
                parts = []
                async with advisor.run_stream(
                    prompt, usage_limits=UsageLimits(request_limit=2)
                ) as response:
                    async for piece in response.stream_text(delta=True):
                        parts.append(piece)
                        emit("token", text=piece)
                return "".join(parts)

            result.advice = await asyncio.wait_for(stream_advice(), 45)
    except Exception:
        # The numeric comparison remains available with an offline or unconfigured provider.
        result.advice = None
    return result


async def simulate(store, models, request):
    return await add_advice(simulate_snapshot(store, request), models)


async def what_if(deps, request):
    scenario = request.simulation
    if scenario is None:
        source = "\n".join([request.text or "", *[await read_text(deps, key) for key in request.file_ids]])
        scenario = await deps.infer(
            deps.models.fast,
            SimulationRequest,
            "从用户给定的周一和每个新增项的周课内外分钟数提取试算输入，区分学分和分钟。",
            deps.evidence(source),
        )
    result = simulate_snapshot(deps.store, scenario)
    deps.run.emit(
        "token",
        text=(
            f"每周可用自习 {result.baseline.weekly_free_study_hours} → {result.scenario.weekly_free_study_hours} 小时；"
            f"高负荷 {result.baseline.high_load_days} → {result.scenario.high_load_days} 天；"
            f"休息余量 {result.baseline.weekly_rest_hours} → {result.scenario.weekly_rest_hours} 小时。\n"
        ),
    )
    await add_advice(result, deps.models, deps.run.emit)
    deps.run.result = SimulationOutcome(request=scenario, report=result)
    return ""
