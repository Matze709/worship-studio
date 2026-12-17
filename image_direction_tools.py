"""Image selection and inheritance helpers for song image direction."""
from pathlib import Path
from combination_tools import child_rows

def plan_image_choices(rows):
    """List existing image positions, including image children of combinations."""
    result=[]
    seen=set()
    for i,row in enumerate(rows,1):
        for item in child_rows(row) if row.get('kind')=='combination' else [row]:
            path=item.get('path')
            if item.get('kind')!='image' or not isinstance(path,str) or not path or path in seen:continue
            seen.add(path)
            title=item.get('title') or Path(path).name
            result.append((f'{i:02d} · {title}',path))
    return result

def effective_direction(mapping,index):
    for j in range(index,-1,-1):
        value=mapping.get(str(j))
        if value:return value
    return ''
