import argparse, math
from pathlib import Path
import yaml, torch
from torch.utils.data import DataLoader
from .model import SeriaConfig, SeriaModel
from .tokenizer import load_tokenizer
from .data import TextTokenDataset, InstructionDataset


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--config",default="configs/seria.yaml")
    ap.add_argument("--split",choices=["validation","test"],default="test")
    ap.add_argument("--checkpoint",default=None)
    args=ap.parse_args()
    cfg=yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model=SeriaModel(SeriaConfig(**cfg["model"])).to(device)
    ckpt=args.checkpoint or str(Path(cfg["training"]["output_dir"])/"seria-pretrain-final.pt")
    state=torch.load(ckpt,map_location=device,weights_only=False)
    model.load_state_dict(state["model"]); model.eval()
    tok,_=load_tokenizer(cfg["tokenizer"]["path"])
    dc=cfg["data"]; root=Path(dc["dir"])
    ds=TextTokenDataset(root/dc[f"pretrain_{args.split}"],tok,cfg["model"]["max_seq_len"])
    loader=DataLoader(ds,batch_size=1)
    losses=[]
    with torch.no_grad():
        for x,y in loader:
            x=x.to(device); y=y.to(device)
            with torch.autocast(device_type="cuda",dtype=torch.float16,enabled=device.type=="cuda"):
                _,loss=model(x,y)
            losses.append(loss.item())
    mean=sum(losses)/len(losses)
    print(f"{args.split}: loss={mean:.4f} | perplexité={math.exp(min(mean,20)):.2f} | batches={len(losses)}")


if __name__=="__main__": main()
