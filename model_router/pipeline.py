from typing import List, Callable
from .router_types import RouterContext

RouterFilter = Callable[[RouterContext], RouterContext]

def run_pipeline(context: RouterContext, filters: List[RouterFilter]) -> RouterContext:
    """
    Runs a sequence of filters on the context.
    """
    context.add_trace("Pipeline started")
    
    for filter_func in filters:
        try:
            context = filter_func(context)
        except Exception as e:
            context.add_trace(f"Error in {filter_func.__name__}: {str(e)}")
            # Decide whether to break or continue. Usually break if a filter fails critically.
            break
            
    context.add_trace("Pipeline finished")
    return context
