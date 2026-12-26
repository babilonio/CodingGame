strategy::Plan variant(const string& name){
    strategy::Plan c;
    if(name=="commit") c.unblock=0;
    else if(name=="production") c.substeps=0;
    else if(name=="temporary") c.commit=0;
    else if(name=="deep") c.depth=5;
    else if(name=="smaller") c.deficit=3;
    else if(name=="off") c.substeps=c.unblock=0;
    else if(name!="candidate") throw invalid_argument(name);
    return c;
}
