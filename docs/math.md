# The maths

[MediaPipe Hands](https://arxiv.org/abs/2006.10214) finds 21 points on each hand. Everything below is HandWave's own.

## The true shape of the hand

MediaPipe gives $x$ as a share of the width and $y$ as a share of the height. In a 16:9 picture that squeezes hands sideways by 1.78, which bends every angle. So first $x' = x\cdot\frac{\text{width}}{\text{height}}$.

## Is a finger straight?

At a joint $b$ between the points $a$ and $c$:

$$\theta = \arccos\frac{(a-b)\cdot(c-b)}{|a-b|\,|c-b|}$$

A straight finger has 180°. From 150° on it counts as extended. Angles do not change when the hand turns or moves closer.

The thumb is different. In a fist it lies on the fingers, so what counts is the gap between its tip $t$ and the nearest finger bone from $a$ to $b$:

$$s = \operatorname{clamp}\!\left(\frac{(t-a)\cdot(b-a)}{|b-a|^2},0,1\right), \qquad \text{gap} = \frac{|t - a - s(b-a)|}{\text{palm length}}$$

It is out from 0.37 palm lengths.

## Your own gestures

A recording becomes the five straightness scores and the hand's path. A new hand is compared with each saved one by its distance, and the nearest wins if it is close enough:

$$d(a,b)=\sqrt{\sum_i (a_i-b_i)^2}$$

Two gestures closer than 0.18 are reported as too similar when you record them.

## No flicker

A pose must fill at least 70% of the last 0.4 s and hold for 0.25 s.

## Swipes

Within 0.08 to 0.9 s the hand must move at least 12% of the picture (10% up or down), faster than 0.4 pictures per second, and mostly along one axis: twice as far sideways as up or down, or 1.5 times the other way.

## A steady pointer: the 1€ filter

$$\hat x_k = \alpha x_k + (1-\alpha)\hat x_{k-1}, \qquad \alpha = \frac{1}{1 + \frac{1}{2\pi f_c\,\Delta t}}, \qquad f_c = f_{min} + \beta\,|\dot x|$$

When the hand is slow, the cut-off $f_c$ is low and shaking disappears. When it is fast, $f_c$ rises and the pointer keeps up.

Reference: G. Casiez, N. Roussel and D. Vogel, [1€ Filter](https://gery.casiez.net/1euro/), CHI 2012.
