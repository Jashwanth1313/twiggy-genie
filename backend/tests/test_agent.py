from types import SimpleNamespace as N
from app import agent

def test_chat_restrictions_and_approval_phrase():
    assert agent.restrictions("Something spicy, no peanuts. I'm vegetarian") == ({"peanut"}, "veg")
    assert agent.restrictions("I am allergic to dairy and soy")[0] == {"dairy", "soy"}
    assert agent.YES.fullmatch("Yes, place my order")
    assert not agent.YES.fullmatch("yes but make it two")

def test_groq_adapter(monkeypatch):
    import asyncio, json
    def chunk(content=None, calls=None):
        return N(choices=[N(delta=N(content=content, tool_calls=calls))])
    def part(args, id=None, name=None):
        return N(index=0, id=id, function=N(name=name, arguments=args))
    class Fake:
        def __init__(self, **_): self.chat = N(completions=self)
        async def create(self, **_):
            async def gen():
                for c in (chunk("hi"), chunk(calls=[part('{"a":', "1", "get_menu")]), chunk(calls=[part("1}")])):
                    yield c
            return gen()
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(agent, "AsyncOpenAI", Fake)
    async def go(): return [x async for x in agent.llm("s", [{"role": "user", "content": "q"}], [])]
    out = asyncio.run(go())
    call = out[-1][1].content[1]
    assert out[0] == ("text", "hi") and (call.name, call.input) == ("get_menu", {"a": 1})
    msgs = agent.to_openai("s", [{"role": "assistant", "content": out[-1][1].content},
        {"role": "user", "content": [{"tool_use_id": "1", "content": json.dumps({"result": [{"id": "x"}] * 20})}]}])
    assert msgs[2]["role"] == "tool" and json.loads(msgs[2]["content"])["not_shown"] == 12
