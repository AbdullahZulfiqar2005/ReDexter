"""Bridge between the CLI and a dedicated Colab scratch notebook via Google's colab-mcp."""
import asyncio
import base64
import json
import sys
import webbrowser
import zlib
from pathlib import Path

from colab_mcp.session import COLAB, SCRATCH_PATH, ColabProxyClient, ColabWebSocketServer


async def main():
    async with ColabWebSocketServer() as ws, ColabProxyClient(ws) as proxy:
        url = f"{COLAB}{SCRATCH_PATH}#mcpProxyToken={ws.token}&mcpProxyPort={ws.port}"
        if not webbrowser.open_new(url):
            raise RuntimeError("Open this CLI on a machine with your browser and Colab login")
        print("Select a GPU in Colab and keep this dedicated tab open.", file=sys.stderr)
        await asyncio.wait_for(ws.connection_live.wait(), 300)
        await asyncio.wait_for(proxy._start_task, 60)
        client = proxy.proxy_mcp_client

        async def call(tool, **args):
            result = await client.call_tool(tool, args, timeout=1200)
            return json.loads(result.content[0].text)

        async def add(index, code):
            cell = await call("add_code_cell", cellIndex=index, language="python", code=code)
            return cell["newCellId"]

        async def run(cell):
            result = await call("run_code_cell", cellId=cell)
            lines = []
            for output in result.get("outputs", []):
                if output.get("output_type") == "error":
                    raise RuntimeError(output.get("evalue", "Colab cell failed"))
                if output.get("name") == "stdout":
                    txt = output.get("text", [])
                    lines.extend(txt if isinstance(txt, list) else [str(txt)])
            return "".join(lines).strip()

        probe = await add(0, "import torch\nprint('READY' if torch.cuda.is_available() else 'GPU required', flush=True)")
        for _ in range(40):
            if (await run(probe)).endswith("READY"):
                break
            await asyncio.sleep(10)
        else:
            raise TimeoutError("Colab GPU not selected. No model loaded.")
        await run(await add(1, "import subprocess, sys\nsubprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'bitsandbytes>=0.46.1', 'accelerate'])"))
        code = Path(__file__).with_name("worker.py").read_text()
        worker_cell = await add(2, code)
        metadata = await run(worker_cell)
        if not metadata.splitlines() or not metadata.splitlines()[-1].startswith("{"):
            meta_cell = await add(3, "import json\nprint(json.dumps(metadata) if 'metadata' in globals() else 'LOADING', flush=True)")
            for _ in range(40):
                out_str = await run(meta_cell)
                last = out_str.splitlines()[-1] if out_str.splitlines() else ""
                if last.startswith("{"):
                    metadata = last
                    break
                await asyncio.sleep(10)
        if not metadata.splitlines() or not metadata.splitlines()[-1].startswith("{"):
            raise RuntimeError(f"Worker cell did not produce JSON metadata on Colab (got: {metadata[:200]!r}).")
        print(json.dumps(json.loads(metadata.splitlines()[-1])), flush=True)
        cell = await add(4, "# ReDexter request")
        while line := await asyncio.to_thread(sys.stdin.readline):
            payload = base64.b64encode(zlib.compress(line.encode())).decode()
            code = ("import base64, zlib\n"
                    f"req = json.loads(zlib.decompress(base64.b64decode('{payload}')))\n"
                    "print(json.dumps(infer(req)), flush=True)")
            await call("update_cell", cellId=cell, content=code)
            answer = await run(cell)
            print(json.dumps(json.loads(answer.splitlines()[-1])), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
