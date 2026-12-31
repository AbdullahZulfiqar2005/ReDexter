.class public Lsample/Label;
.super Ljava/lang/Object;

.method public static matches(Ljava/lang/Object;)Z
    .locals 1
    check-cast p0, Ljava/lang/String;
    const-string v0, "Ready" # keep
    invoke-virtual {v0, p0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    return v0
.end method
