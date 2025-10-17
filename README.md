# Module control-groups 

The goal of this module is to prevent having to write your own code to control other viam components in parallel. Kinda like a customizable base.

## Model michaellee1019:control-groups:servo

Provides ability to control multiple servos in parallel as if it was one.

### Configuration
The following attribute template can be used to configure this model:

```json
{
  "servos": [
    {
      "name": "servo-1",
      "inverted": true
    },
    {
      "name": "servo-2"
    }
  ]
}
```

#### Attributes

The following attributes are available for this model:

| Name          | Type    | Inclusion | Description                |
|---------------|---------|-----------|----------------------------|
| `servos`      | object  | Required  | provide a list of json objects here with at least a `name` field which matches the name of other servos available to this machine part. Optionally, `inverted` can be set to true to have the servo move in the opposive degree (180 - angle) relative to other servos in the list.

## Future considerations
- A similar motor, gantry, and gripper? models 
- A  `factor` attribute that changes rpm relative to other motors