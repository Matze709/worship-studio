"""Flat, ordered plan with groups determined by heading boundaries."""
def group_start(rows,index):
    if index is None or not 0<=index<len(rows):return None
    return next((i for i in range(index,-1,-1) if rows[i].get('kind')=='heading'),None)

def group_end(rows,index):
    return next((i for i in range(index+1,len(rows)) if rows[i].get('kind')=='heading'),len(rows))

def insertion_index(rows,selected):
    if selected is None or not 0<=selected<len(rows):return len(rows)
    if rows[selected].get('kind')=='heading':return group_end(rows,selected)
    return selected+1

def move_entry(rows,index,direction):
    """Move a heading together with its children; normal entries move one slot."""
    if not 0<=index<len(rows) or direction not in (-1,1):return index
    if rows[index].get('kind')!='heading':
        other=index+direction
        if not 0<=other<len(rows):return index
        rows[index],rows[other]=rows[other],rows[index]
        return other
    end=group_end(rows,index)
    if direction==-1:
        previous=group_start(rows,index-1)
        if previous is None:return index
        rows[previous:end]=rows[index:end]+rows[previous:index]
        return previous
    if end==len(rows):return index
    after=group_end(rows,end)
    rows[index:after]=rows[end:after]+rows[index:end]
    return index+after-end
