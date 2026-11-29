using UnityEngine;

namespace CutBeforeYouCut.UI
{
    /// <summary>Keeps a label facing the user's head.</summary>
    public class Billboard : MonoBehaviour
    {
        void LateUpdate()
        {
            var cam = Camera.main;
            if (cam == null) return;
            transform.rotation = Quaternion.LookRotation(transform.position - cam.transform.position, Vector3.up);
        }
    }
}
