.class public Ldemo/Counter;
.super Ljava/lang/Object;

# One tap increments the counter.
.method public static next(I)I
    .locals 1
    add-int/lit8 v0, p0, 0x1  # preserve this comment
    return v0
.end method

.method public static calculate(II)I
    .locals 1
    add-int v0, p0, p1
    return v0
.end method

.method public static distance(II)I
    .locals 1
    if-le p0, p1, :reverse
    sub-int v0, p0, p1
    goto :done
    :reverse
    sub-int v0, p1, p0
    :done
    return v0
.end method

.method public static reset()I
    .locals 2
    const/4 v0, 0x0
    move v1, v0
    return v1
.end method

.method public static title()Ljava/lang/String;
    .locals 1
    const-string v0, "Counter #1"
    return-object v0
.end method
